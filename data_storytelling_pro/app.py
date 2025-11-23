import io
import os
import json
import logging
import requests
import pandas as pd
import numpy as np
import plotly
import plotly.express as px
from flask import Flask, request, jsonify, render_template, send_file
import PyPDF2
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import re
import nltk
from nltk.tokenize import sent_tokenize
from nltk.corpus import stopwords
from pptx import Presentation
from pptx.util import Pt
from datetime import datetime
import google.generativeai as genai
import time
import tempfile

# --- EXTERNAL MODULE DEPENDENCY ---
# NOTE: This fallback is used if 'modules/data_processing.py' is missing.
try:
    from modules.data_processing import merge_files
except ImportError:
    logger.warning("modules/data_processing.py not found. Using simple fallback merge function.")
    def merge_files(files, operation, **kwargs):
        dfs = []
        for file in files:
            try:
                if file.endswith('.csv'): dfs.append(pd.read_csv(file))
                elif file.endswith(('.xlsx', '.xls')): dfs.append(pd.read_excel(file))
            except Exception: continue
        if operation == 'merge' and kwargs.get('merge_type') == 'vertical' and dfs:
            result = pd.concat(dfs, ignore_index=True)
            return result, {"info": f"Fallback vertical merge of {len(dfs)} files completed."}
        return pd.DataFrame(), {"error": "Fallback implementation failed or operation unsupported."}


# --- Flask App Initialization ---
app = Flask(__name__)
DATA_FILE = 'data.csv'
app.secret_key = 'a_very_long_and_random_string_for_flask_security'

# --- Logging Setup ---
os.makedirs('logs', exist_ok=True)
logging.basicConfig(
    filename='logs/app.log',
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# --- API Configuration ---
# Gemini API (Used for ALL AI functions now)
GEMINI_MODEL = 'gemini-2.5-flash'
gemini_api_key = "AIzaSyAy3UeCICAaA_JHVJ2CnHLGk4nNCSXAwc4" # REPLACE with your actual key
genai.configure(api_key=gemini_api_key)

# --- Valid Plot Types ---
VALID_PLOT_TYPES = ['pie', 'bar', 'line', 'histogram', 'scatter']

# Download required NLTK data
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt')

try:
    nltk.data.find('corpora/stopwords')
except LookupError:
    nltk.download('stopwords')

# ============================================================================
# --- HELPER FUNCTIONS ---
# ============================================================================

# --- PDF & PPT Helpers ---

def extract_pdf_text(pdf_file):
    pdf_reader = PyPDF2.PdfReader(pdf_file)
    text = ""
    for page in pdf_reader.pages:
        page_text = page.extract_text() or ""
        if page_text.strip(): text += page_text + " "
    return text.strip() if text.strip() else "No text extracted from PDF."

def search_topic(text, topic, top_k=3, chunk_size=1024): 
    if not text or text == "No text extracted from PDF.": return "No text available for search."
    text, topic = text.lower(), topic.lower()
    text = re.sub(r'[^\w\s]', ' ', text)
    words = text.split()
    chunks = [' '.join(words[i:i + chunk_size]) for i in range(0, len(words), chunk_size)]
    if not chunks: return "No valid text chunks found."
    
    try:
        vectorizer = TfidfVectorizer(stop_words='english')
        tfidf_matrix = vectorizer.fit_transform(chunks)
        topic_vec = vectorizer.transform([topic])
        similarities = cosine_similarity(topic_vec, tfidf_matrix).flatten()
        top_k_indices = similarities.argsort()[-top_k:][::-1]
        relevant_chunks = [chunks[i] for i in top_k_indices if similarities[i] > 0.05]
        return ' '.join(relevant_chunks) if relevant_chunks else "Topic not found in the PDF."
    except Exception as e:
        return f"Topic not found in the PDF."

def generate_ppt_from_summary(topic, summary_text, num_slides=5):
    prs = Presentation()
    prs.slides.add_slide(prs.slide_layouts[0]).shapes.title.text = f"Presentation on {topic}"
    sentences = sent_tokenize(summary_text) if summary_text else ["No content available to display."]
    
    num_sentences = len(sentences)
    sentences_per_slide = [num_sentences // num_slides + (1 if i < num_sentences % num_slides else 0) for i in range(num_slides)]
    current_sentence_index = 0
    bullet_layout = prs.slide_layouts[1]
    
    for i in range(num_slides):
        s = prs.slides.add_slide(bullet_layout)
        s.shapes.title.text = f"{topic} (Part {i+1})"
        tf = s.placeholders[1].text_frame
        
        for j in range(sentences_per_slide[i]):
            if current_sentence_index < len(sentences):
                p = tf.add_paragraph() if j > 0 else tf.paragraphs[0]
                p.text = sentences[current_sentence_index]
                p.level = 0
                p.font.size = Pt(18)
                current_sentence_index += 1
            else: break
    
    os.makedirs('uploads', exist_ok=True)
    safe_topic = re.sub(r"[^\w\-]+", "_", topic.strip()) or "topic"
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    pptx_path = os.path.join('uploads', f"{safe_topic}_summary_{ts}.pptx")
    prs.save(pptx_path)
    return pptx_path

# --- Data Helpers ---

def standardize_column_names(df):
    df.columns = [re.sub(r'[^a-zA-Z0-9_]', '', col.lower().replace(' ', '_')) for col in df.columns]
    return df

def convert_numpy_types(obj):
    if isinstance(obj, dict): return {key: convert_numpy_types(value) for key, value in obj.items()}
    elif isinstance(obj, list): return [convert_numpy_types(item) for item in obj]
    elif pd.isna(obj): return None
    elif isinstance(obj, (np.integer, np.floating)): return obj.item()
    elif isinstance(obj, np.ndarray): return obj.tolist()
    return obj

def parse_date_column(df, col):
    if col not in df.columns: return None
    df_copy = df.copy()
    date_formats = ["%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m-%d-%Y"]
    for fmt in date_formats:
        try:
            df_copy[col] = pd.to_datetime(df_copy[col], format=fmt, errors='coerce')
            if df_copy[col].notna().sum() > len(df_copy) * 0.8: return df_copy[col]
        except: continue
    return None

def to_numeric_safe(df, col):
    if col not in df.columns: return None
    df_copy = df.copy()
    try:
        df_copy[col] = pd.to_numeric(df_copy[col], errors='coerce')
        if df_copy[col].notna().sum() > len(df_copy) * 0.8: return df_copy[col]
    except: pass
    return None

def analyze_trends(df):
    trends = []
    for col in df.select_dtypes(include=np.number).columns:
        data = df[col].dropna()
        if data.empty: continue
        mean, std = data.mean(), data.std()
        outliers = data[abs(data - mean) > 2 * std]
        if not outliers.empty: trends.append(f"Column '{col}' has {len(outliers)} outliers, e.g., {outliers.iloc[:2].tolist()}.")
        if len(data) > 1 and data.iloc[0] != 0:
            growth = (data.iloc[-1] - data.iloc[0]) / data.iloc[0] * 100
            if abs(growth) > 20: trends.append(f"Column '{col}' shows a {growth:.2f}% change from start to end.")
    return trends if trends else ["No strong trends or outliers detected."]

def parse_plot_request(query):
    query = query.lower().strip()
    for p_type in VALID_PLOT_TYPES:
        if p_type in query:
            parts = re.split(r' by | vs ', query.replace(p_type, ''), 1)
            col1 = parts[0].strip().replace(' ', '_').split()[-1]
            col2 = parts[1].strip().replace(' ', '_') if len(parts) > 1 else None
            return (p_type, col1, col2)
    return (None, None, None)

def generate_plot_from_request(df, plot_type, col1, col2=None):
    if col1 not in df.columns: return {"error": f"Column '{col1}' not found."}
    df_copy = df.copy()
    
    try:
        if plot_type == 'pie':
            if df_copy[col1].nunique() > 7: return {"error": "Too many unique values for a pie chart."}
            fig = px.pie(df_copy.groupby(col1).size().reset_index(name='count'), values='count', names=col1)
        elif plot_type == 'bar':
            if col2 and to_numeric_safe(df_copy, col2) is not None:
                fig = px.bar(df_copy.groupby(col1)[col2].sum().reset_index(), x=col1, y=col2)
            else:
                fig = px.bar(df_copy.groupby(col1).size().nlargest(15).reset_index(name='count'), x=col1, y='count')
        elif plot_type == 'line':
            if not col2 or parse_date_column(df_copy, col1) is None: return {"error": "Line chart requires a date and a numeric column."}
            fig = px.line(df_copy.dropna(subset=[col1, col2]), x=col1, y=col2)
        elif plot_type == 'histogram':
            if to_numeric_safe(df_copy, col1) is None: return {"error": "Histogram requires numerical data."}
            fig = px.histogram(df_copy, x=col1)
        elif plot_type == 'scatter':
            if to_numeric_safe(df_copy, col1) is None or to_numeric_safe(df_copy, col2) is None: return {"error": "Scatter requires two numeric columns."}
            fig = px.scatter(df_copy, x=col1, y=col2)
            
        return json.loads(fig.to_json())
    except Exception as e:
        logger.error(f"Error generating plot: {str(e)}")
        return {"error": f"Plot generation failed: {str(e)}"}

def get_story_and_plot_base64(df):
    story = ["**Key Trends and Insights**: " + "; ".join(analyze_trends(df))]
    table_data = df.head(100).replace({np.nan: None}).to_dict('records')
    return " ".join(story), None, table_data

# ============================================================================
# --- GEMINI AI CORE FUNCTIONS (Unified) ---
# ============================================================================

# Function to generate abstractive summary (used by PDF route)
def generate_summary_gemini(text, topic):
    try:
        model = genai.GenerativeModel(GEMINI_MODEL) 
        prompt = f"""
        Please summarize the following text about '{topic}' in a clear, highly structured format suitable for a student's exam preparation. 
        **Instructions for Output:** 1. Use **Markdown headings** (H3). 2. Use **bullet points** and **emojis** (like 🧠, 💡, or ✨). 3. Focus on core concepts.
        Text to summarize:\n{text}
        """
        response = model.generate_content(prompt)
        if response.text: return response.text
        return "Failed to generate summary. The content may be sensitive or unrelated to the topic."
    except Exception as e:
        logger.error(f"Error in Gemini summarization: {str(e)}")
        return f"An error occurred during summarization: {e}"

# Function for data analysis chat (used by /chat route)
def ask_agent(query, df):
    """Handles a query using the Gemini API for data analysis."""
    if not gemini_api_key: return "Error: Gemini API key is not configured."
    
    # 1. Build the context prompt
    prompt_parts = [f"You are an expert data analyst. The dataset has {df.shape[0]} rows and {df.shape[1]} columns. Answer the user question based on the data provided:"]
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            stats = df[col].dropna().agg(['min', 'max', 'mean'])
            prompt_parts.append(f"- '{col}' (NUMERIC): Min: {stats['min']:.2f}, Max: {stats['max']:.2f}, Mean: {stats['mean']:.2f}.")
        else:
            top_values = df[col].value_counts().head(3).index.tolist()
            prompt_parts.append(f"- '{col}' (CATEGORICAL): Top 3 values: {', '.join(map(str, top_values))}.")
    
    prompt_parts.append(f"\nTrends identified by algorithm: {'; '.join(analyze_trends(df))}")
    prompt_parts.append(f"\nFirst 10 rows:\n{df.head(10).to_string()}\n")
    prompt_parts.append(f"User question: {query}. Provide a concise, professional answer.")
    
    final_prompt = "\n".join(prompt_parts).strip()
    
    # 2. Call the Gemini API
    try:
        model = genai.GenerativeModel(GEMINI_MODEL) 
        response = model.generate_content(final_prompt)
        if response.text: return response.text
        return "Error: Failed to get a coherent response from the AI."
    except Exception as e:
        logger.error(f"Error calling Gemini API for chat: {str(e)}")
        return f"An unexpected error occurred during chat: {str(e)}"

# ============================================================================
# --- FLASK ROUTES ---
# ============================================================================

@app.route('/')
def home():
    """Renders the home page (acts as the main hub)."""
    return render_template('index.html')

# --- PDF SUMMARIZER ROUTES ---

@app.route('/pdf_summary', methods=['GET', 'POST'])
def pdf_summary():
    """Handles PDF upload, summarization (Gemini), and PPT generation."""
    summary, error, topic, ppt_filename = None, None, None, None

    if request.method == 'POST':
        pdf_file = request.files.get('pdf')
        topic = request.form.get('topic', '').strip()
        num_slides = int(request.form.get('num_slides', 5))
        
        if not pdf_file or pdf_file.filename == '': error = "Please upload a PDF file."
        elif not pdf_file.filename.endswith('.pdf'): error = "Invalid file type. Please upload a PDF."
        elif not topic: error = "Please provide a topic."
        else:
            try:
                text = extract_pdf_text(pdf_file)
                if text == "No text extracted from PDF.": error = "Failed to extract text from the PDF."
                else:
                    relevant_text = search_topic(text, topic)
                    if relevant_text.startswith("Topic not found"):
                        error = relevant_text
                    else:
                        summary = generate_summary_gemini(relevant_text, topic)
                        
                        if summary and not summary.startswith("An error occurred"):
                            pptx_path = generate_ppt_from_summary(topic, summary, num_slides)
                            ppt_filename = os.path.basename(pptx_path)
                        else: error = summary
            except Exception as e: error = f"An unexpected error occurred: {str(e)}"
    
    return render_template('index.html', summary=summary, error=error, topic=topic, ppt_filename=ppt_filename)

@app.route('/download_ppt/<path:filename>')
def download_ppt(filename):
    uploads_dir = os.path.join(app.root_path, 'uploads')
    try:
        return send_file(os.path.join(uploads_dir, filename), as_attachment=True)
    except FileNotFoundError:
        return "File not found.", 404

# --- DATA ANALYSIS ROUTES ---

@app.route('/upload_data', methods=['POST'])
def upload_data():
    """Handles data file uploads, merging, and saving data.csv."""
    if 'file' not in request.files: return jsonify(error="No file part in the request.")
    files = request.files.getlist('file')
    if not files or all(f.filename == '' for f in files): return jsonify(error="No selected files.")
        
    try:
        temp_files = []
        with tempfile.TemporaryDirectory() as temp_dir:
            for file in files:
                if file.filename:
                    file_path = os.path.join(temp_dir, file.filename)
                    file.save(file_path)
                    temp_files.append(file_path)
            
            # Data merging logic
            merge_option = request.form.get('merge_option', 'merge')
            merge_type = request.form.get('merge_type', 'vertical')
            key_column = request.form.get('key_column', None)
            remove_duplicates = request.form.get('remove_duplicates', 'false').lower() == 'true'
            align_columns = request.form.get('align_columns', 'false').lower() == 'true'
            
            df, operation_info = merge_files(temp_files, merge_option, merge_type=merge_type, key_column=key_column, remove_duplicates=remove_duplicates, align_columns=align_columns)
            
            if df.empty: return jsonify(error=operation_info.get('error', 'Merged data is empty.'))
            
            df = standardize_column_names(df)
            df.to_csv(DATA_FILE, index=False)
            
            story, plot_data, table_data = get_story_and_plot_base64(df)
            
            response_data = {
                'story': story,
                'columns': df.columns.tolist(),
                'table_data': table_data,
                'merge_info': operation_info
            }
            return jsonify(convert_numpy_types(response_data))
    
    except Exception as e:
        logger.error(f"Error during file processing: {str(e)}")
        return jsonify(error=f"An unexpected error occurred during file processing: {str(e)}")

@app.route('/chat', methods=['POST'])
def chat():
    """Handles chatbot queries (Gemini), supports plot requests and data questions."""
    query = request.json.get('query')
    if not query: return jsonify(response="Please provide a query.")
    
    try:
        if not os.path.exists(DATA_FILE): return jsonify(response="Please upload a data file first.")
        
        df = pd.read_csv(DATA_FILE)
        standardized_query = query.lower().strip().replace('-', '_')
        plot_type, col1, col2 = parse_plot_request(standardized_query)
        
        plot_data = None
        if plot_type:
            plot_data = generate_plot_from_request(df, plot_type, col1, col2)
            if isinstance(plot_data, dict) and 'error' in plot_data:
                # If plot fails, ask Gemini to explain why and analyze the columns.
                response = ask_agent(f"I tried to generate a {plot_type} chart for '{col1}'" + (f" by '{col2}'" if col2 else "") + f" but it failed with error: {plot_data['error']}. Explain the data trend for these columns.", df)
                return jsonify(response=response, plot_data=None)
                
            # If plot succeeds, ask Gemini to describe the key findings.
            response = ask_agent(f"Generated a {plot_type} chart for '{col1}'" + (f" by '{col2}'" if col2 else "") + ". Describe the key findings in this chart.", df)
            return jsonify(response=response, plot_data=plot_data)
            
        # General question: ask Gemini for data analysis
        response = ask_agent(query, df)
        return jsonify(response=response)
        
    except Exception as e:
        logger.error(f"Error in chat route: {str(e)}")
        return jsonify(response=f"An error occurred: {str(e)}")

@app.route('/generate_chart', methods=['POST'])
def generate_chart():
    """Generates a chart based on selected columns and chart type (manual request)."""
    data = request.json
    plot_type = data.get('plot_type')
    selected_cols = data.get('selected_cols', [])
    
    if not os.path.exists(DATA_FILE): return jsonify(error="No data file uploaded.")
    if not plot_type: return jsonify(error="Please select a chart type.")
    if not selected_cols or len(selected_cols) < 1: return jsonify(error="Please select at least one column.")

    try:
        df = pd.read_csv(DATA_FILE)
        col1 = selected_cols[0]
        col2 = selected_cols[1] if len(selected_cols) > 1 else None
        
        plot_data = generate_plot_from_request(df, plot_type, col1, col2)
        if isinstance(plot_data, dict) and 'error' in plot_data: return jsonify(error=plot_data['error'])
        
        return jsonify(plot_data=plot_data)
    except Exception as e:
        return jsonify(error=f"An error occurred while generating the chart: {str(e)}")

if __name__ == '__main__':
    # Ensure necessary directories exist
    os.makedirs('uploads', exist_ok=True)
    os.makedirs('modules', exist_ok=True) 
    os.makedirs('templates', exist_ok=True)
    app.run(debug=True)