import pandas as pd
import os
from typing import List, Tuple, Dict, Any, Union
import re
import numpy as np
import logging

# Setup basic logging for the module
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def standardize_column_names_dp(df: pd.DataFrame) -> pd.DataFrame:
    """Standardizes column names by converting to lowercase and replacing spaces with underscores."""
    df.columns = [re.sub(r'[^a-zA-Z0-9_]', '', col.lower().replace(' ', '_')) for col in df.columns]
    return df

def read_file_to_df(file_path: str) -> pd.DataFrame:
    """Reads a CSV or XLSX file into a pandas DataFrame."""
    try:
        if file_path.endswith('.csv'):
            return pd.read_csv(file_path, encoding='utf-8', encoding_errors='ignore') 
        elif file_path.endswith('.xlsx'):
            return pd.read_excel(file_path)
        else:
            raise ValueError(f"Unsupported file type: {os.path.basename(file_path)}")
    except Exception as e:
        logging.error(f"Error reading file {os.path.basename(file_path)}: {e}")
        raise Exception(f"Error reading file {os.path.basename(file_path)}: {e}")


def compare_files(file_paths: List[str]) -> Dict[str, Any]:
    """Performs basic structural comparison between exactly two files."""
    if len(file_paths) != 2:
        return {"error": "Comparison requires exactly two files."}

    try:
        dfs = [standardize_column_names_dp(read_file_to_df(path)) for path in file_paths]
    except Exception as e:
        return {"error": f"Error loading files for comparison: {str(e)}"}
        
    df1, df2 = dfs[0], dfs[1]
    
    col_names_1 = set(df1.columns)
    col_names_2 = set(df2.columns)
    
    common_cols = list(col_names_1 & col_names_2)
    unique_cols_1 = list(col_names_1 - col_names_2)
    unique_cols_2 = list(col_names_2 - col_names_1)

    max_cols = max(len(col_names_1), len(col_names_2))
    structural_similarity_score = round(len(common_cols) / max_cols * 100, 2) if max_cols else 0

    comparison_info = {
        "summary": f"Comparing File 1 ({len(df1)} rows, {len(df1.columns)} cols) and File 2 ({len(df2)} rows, {len(df2.columns)} cols).",
        "file_1_rows": len(df1),
        "file_2_rows": len(df2),
        "common_columns": common_cols,
        "unique_to_file_1": unique_cols_1,
        "unique_to_file_2": unique_cols_2,
        "structural_similarity_score": structural_similarity_score,
        "structural_insight": (
            "The files have a high degree of structural similarity." if structural_similarity_score > 70
            else "The files have significant structural differences."
        )
    }
    
    if 'roll_no' in common_cols and pd.api.types.is_numeric_dtype(df1['roll_no']) and pd.api.types.is_numeric_dtype(df2['roll_no']):
        try:
            mean1 = df1['roll_no'].mean()
            mean2 = df2['roll_no'].mean()
            diff_pct = (mean2 - mean1) / mean1 * 100 if mean1 != 0 else np.inf
            comparison_info['roll_no_mean_comparison'] = {
                "file1_mean": mean1,
                "file2_mean": mean2,
                "difference_percent": round(diff_pct, 2) if np.isfinite(diff_pct) else "Infinite/Zero denominator"
            }
        except:
            pass
            
    return {"compare_info": comparison_info}


def merge_files(
    file_paths: List[str], 
    merge_option: str,
    merge_type: str = 'vertical', 
    key_column: Union[str, None] = None, 
    remove_duplicates: bool = False,
    align_columns: bool = False
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Handles merging or comparing of multiple data files.
    NOTE: `remove_duplicates` and `align_columns` must be passed as Python booleans.
    """
    
    if merge_option.lower() == "compare":
        if len(file_paths) != 2:
            return pd.DataFrame(), {"error": "Comparison mode requires exactly two files."}
        return pd.DataFrame(), compare_files(file_paths)

    dfs = []
    try:
        for path in file_paths:
            df = read_file_to_df(path)
            dfs.append(standardize_column_names_dp(df))
    except Exception as e:
        return pd.DataFrame(), {"error": f"Error loading files for merging: {str(e)}"}

    if not dfs:
        return pd.DataFrame(), {"info": "No valid files to merge."}

    # --- 3. Perform Merge Operation ---
    if merge_type == 'vertical':
        pre_rows = sum(len(df) for df in dfs)
        
        # In vertical merge, sort=False is used for efficiency. The 'align_columns' checkbox 
        # technically affects the alignment strategy (outer join vs strict inner), 
        # but pd.concat defaults to outer join behavior which accommodates misalignment.
        final_df = pd.concat(dfs, ignore_index=True, sort=False)
        
        merge_info = {
            "type": "Vertical (Concatenation)",
            "initial_rows": pre_rows,
            "final_columns": len(final_df.columns),
            "alignment": "Columns combined (non-common columns filled with NaN)."
        }
        
    elif merge_type == 'horizontal':
        if len(dfs) < 2:
            return pd.DataFrame(), {"error": "Horizontal merge requires at least two files."}

        if not key_column:
            return pd.DataFrame(), {"error": "Horizontal merge requires a 'key_column' to join on."}
        
        standardized_key = re.sub(r'[^a-zA-Z0-9_]', '', key_column.lower().replace(' ', '_'))
        
        for i, df in enumerate(dfs):
            if standardized_key not in df.columns:
                return pd.DataFrame(), {"error": f"Key column '{key_column}' (standardized to '{standardized_key}') not found in all files (missing in file {i+1})."}
        
        final_df = dfs[0]
        for i in range(1, len(dfs)):
            final_df = pd.merge(final_df, dfs[i], on=standardized_key, how='outer', suffixes=(f'_f{i}', f'_f{i+1}'))
        
        merge_info = {
            "type": "Horizontal (Join)",
            "join_key": key_column,
            "join_type": "Outer Join",
            "final_columns": len(final_df.columns),
        }
    else:
        return pd.DataFrame(), {"error": f"Invalid merge type: {merge_type}. Use 'vertical' or 'horizontal'."}

    # --- 4. Remove Duplicates ---
    if remove_duplicates and not final_df.empty:
        try:
            pre_dup_rows = len(final_df)
            final_df.drop_duplicates(inplace=True)
            duplicates_removed = pre_dup_rows - len(final_df)
            merge_info["duplicates_removed"] = duplicates_removed
        except Exception as e:
            # Robust error handling for unhashable types
            logging.error(f"Error during drop_duplicates: {e}")
            return pd.DataFrame(), {"error": f"Error during duplicate removal: Check for complex unhashable column types. Original error: {str(e)}"}
    else:
        duplicates_removed = 0
        merge_info["duplicates_removed"] = 0

    merge_info["final_rows"] = len(final_df)

    # --- 5. Final Message ---
    if merge_type == "vertical":
        if remove_duplicates:
            merge_info["info"] = f"Vertical merge of {len(file_paths)} files. Total rows reduced from {pre_rows} to {len(final_df)} ({duplicates_removed} duplicates removed)."
        else:
            merge_info["info"] = f"Vertical merge of {len(file_paths)} files resulting in {len(final_df)} rows and {len(final_df.columns)} columns."
    elif merge_type == "horizontal":
        merge_info["info"] = f"Horizontal merge of {len(file_paths)} files on key '{key_column}', resulting in {len(final_df)} rows and {len(final_df.columns)} columns."

    return final_df, merge_info