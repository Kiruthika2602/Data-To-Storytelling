// Global scope variables
let uploadedFiles = []; // To store files chosen via button click or drag/drop

document.addEventListener('DOMContentLoaded', () => {
    // --- UI Element References ---
    const toggleButton = document.getElementById('theme-toggle');
    const html = document.documentElement;
    const dropZone = document.getElementById('drop-zone');
    const fileInput = document.getElementById('file');
    const filePreview = document.getElementById('file-preview');
    const uploadForm = document.getElementById('uploadForm');
    const uploadButton = document.querySelector('#uploadForm button[type="submit"]');
    const resultsSection = document.getElementById('resultsSection');
    const errorSection = document.getElementById('error-message');
    const infoSection = document.getElementById('info-message');
    const comparisonResultsDiv = document.getElementById('comparison-results');
    const dataTableSection = document.getElementById('data-table-section');
    const mergeOption = document.getElementById('merge-option');
    const mergeType = document.getElementById('merge-type');
    const mergeTypeOptions = document.getElementById('merge-type-options');
    const keyColumnOption = document.getElementById('key-column-option');
    
    // --- Theme Logic ---
    const currentTheme = localStorage.getItem('theme') || 'light';
    html.setAttribute('data-theme', currentTheme);
    toggleButton.textContent = currentTheme === 'light' ? 'Toggle Dark Mode' : 'Toggle Light Mode';

    // Helper function to get theme-specific Plotly layout (kept as is)
    function getPlotlyLayoutForTheme(theme) {
        const isDark = theme === 'dark';
        return {
            paper_bgcolor: isDark ? 'rgba(0,0,0,0)' : 'rgba(255,255,255,1)',
            plot_bgcolor: isDark ? 'rgba(0,0,0,0)' : 'rgba(255,255,255,0.9)',
            font: { family: 'Arial', color: isDark ? 'white' : 'black' },
            title_font: { family: 'Arial', color: isDark ? 'white' : 'black', size: 18 },
            xaxis: { showgrid: true, gridwidth: 1, gridcolor: isDark ? 'rgba(255,255,255,0.3)' : 'rgba(0,0,0,0.2)', zeroline: true, zerolinewidth: 2, zerolinecolor: isDark ? 'rgba(255,255,255,0.5)' : 'rgba(0,0,0,0.5)', showline: true, linewidth: 2, linecolor: isDark ? 'white' : 'black', color: isDark ? 'white' : 'black', title: { font: { family: 'Arial', color: isDark ? 'white' : 'black', size: 14 } }, tickfont: { family: 'Arial', color: isDark ? 'white' : 'black', size: 12 } },
            yaxis: { showgrid: true, gridwidth: 1, gridcolor: isDark ? 'rgba(255,255,255,0.3)' : 'rgba(0,0,0,0.2)', zeroline: true, zerolinewidth: 2, zerolinecolor: isDark ? 'rgba(255,255,255,0.5)' : 'rgba(0,0,0,0.5)', showline: true, linewidth: 2, linecolor: isDark ? 'white' : 'black', color: isDark ? 'white' : 'black', title: { font: { family: 'Arial', color: isDark ? 'white' : 'black', size: 14 } }, tickfont: { family: 'Arial', color: isDark ? 'white' : 'black', size: 12 } },
            legend: { font: { family: 'Arial', color: isDark ? 'white' : 'black' }, bgcolor: isDark ? 'rgba(0,0,0,0.7)' : 'rgba(255,255,255,0.9)', bordercolor: isDark ? 'rgba(255,255,255,0.3)' : 'black', borderwidth: 1 },
            margin: { l: 60, r: 60, b: 60, t: 60, pad: 10 }
        };
    }

    toggleButton.addEventListener('click', () => {
        // ... (Theme toggle logic) ...
        const newTheme = html.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
        html.setAttribute('data-theme', newTheme);
        localStorage.setItem('theme', newTheme);
        toggleButton.textContent = `Toggle ${newTheme === 'light' ? 'Dark' : 'Light'} Mode`;

        document.querySelectorAll('.js-plotly-plot').forEach(plot => {
            const layoutUpdate = getPlotlyLayoutForTheme(newTheme);
            Plotly.relayout(plot.id, layoutUpdate);
        });
    });

    // --- DataTables Initialization Function (THE FIX) ---

    function initializeDataTable(tableData, columns) {
        if (!tableData || tableData.length === 0 || !columns || columns.length === 0) {
            console.warn("No data or columns to initialize DataTable.");
            // Display friendly message in table container
            document.getElementById('data-table-container').innerHTML = 
                '<p class="text-danger">Could not display data table. Data may be empty or corrupted.</p>';
            return;
        }

        // 1. Create DataTables column definitions using the full 'columns' array
        const dtColumns = columns.map(colName => ({
            data: colName,   
            title: colName.replace(/_/g, ' ').toUpperCase(), 
            defaultContent: '' // <<< CRUCIAL FIX: Handles null/missing data points gracefully
        }));

        // 2. Destroy any existing DataTables instance
        if ($.fn.DataTable.isDataTable('#data-table')) {
            $('#data-table').DataTable().destroy();
            // Clear the table header/body to ensure clean re-initialization
            $('#data-table').empty();
        }

        // 3. Initialize DataTables
        $('#data-table').DataTable({
            destroy: true,
            data: tableData,
            columns: dtColumns,
            pageLength: 10,
            responsive: true,
            searching: true,
            ordering: true,
            lengthMenu: [10, 25, 50, 100],
            dom: 'lfrtip'
        });
    }

    // --- File Input & Preview Logic ---
    function updateFilePreview() {
        // Store the files globally for use in the FormData object during submission
        uploadedFiles = Array.from(fileInput.files); 
        filePreview.innerHTML = '';
        
        if (uploadedFiles.length > 0) {
            uploadedFiles.forEach(file => {
                const p = document.createElement('p');
                // Use badge style for better preview
                p.innerHTML = `<span class="badge bg-primary me-2">Selected: ${file.name}</span>`;
                filePreview.appendChild(p);
            });
        }
    }

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.style.backgroundColor = '#e9ecef';
    });
    dropZone.addEventListener('dragleave', () => {
        dropZone.style.backgroundColor = '';
    });
    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.style.backgroundColor = '';
        fileInput.files = e.dataTransfer.files;
        updateFilePreview();
    });
    fileInput.addEventListener('change', updateFilePreview);

    // --- File upload form submission (Refactored to use global files array) ---
    uploadForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        
        const formData = new FormData();
        const mergeOptionValue = mergeOption.value;
        
        // 1. Append non-file form elements
        Array.from(this.elements).forEach(el => {
            if (el.name && el.name !== 'file' && (el.type !== 'checkbox' || el.checked)) {
                formData.append(el.name, el.value);
            } else if (el.type === 'checkbox' && el.name) {
                // Send boolean string for Flask
                formData.append(el.name, el.checked ? 'true' : 'false');
            }
        });
        
        // 2. Append all files
        if (uploadedFiles.length === 0) {
            document.getElementById('error-text').innerText = "Please select at least one file.";
            errorSection.style.display = 'block';
            return;
        }
        uploadedFiles.forEach(file => {
            formData.append('file', file, file.name); 
        });

        // 3. Show loading state
        errorSection.style.display = 'none';
        infoSection.style.display = 'none';
        document.getElementById('error-text').innerText = '';
        document.getElementById('info-text').innerText = '';
        uploadButton.disabled = true;
        uploadButton.textContent = 'Processing...';
        resultsSection.style.display = 'none';

        try {
            const response = await fetch('/upload_data', {
                method: 'POST',
                body: formData,
            });
            
            if (!response.ok) {
                 throw new Error(`Server returned error status: ${response.status}`);
            }
            
            const data = await response.json();

            if (data.error) {
                console.error('Upload error:', data.error);
                errorSection.style.display = 'block';
                document.getElementById('error-text').innerText = data.error;
            } else {
                resultsSection.style.display = 'block';
                
                // --- Comparison Result ---
                if (data.compare_info) {
                    comparisonResultsDiv.style.display = 'block';
                    dataTableSection.style.display = 'none';
                    document.getElementById('visualizations').style.display = 'none';
                    document.getElementById('chatbot-container').style.display = 'none';
                    
                    document.getElementById('info-text').innerText = data.compare_info.summary || 'Files compared successfully!';
                    infoSection.style.display = 'block';
                    
                    // Display comparison details
                    document.getElementById('file-details-table').innerHTML = `
                        <p><strong>Structural Similarity Score:</strong> ${data.compare_info.structural_similarity_score}%</p>
                        <p><strong>Structural Insight:</strong> ${data.compare_info.structural_insight}</p>
                    `;
                    document.getElementById('column-comparison-table').innerHTML = `
                        <h6>Common Columns:</h6> <p>${data.compare_info.common_columns.join(', ')}</p>
                        <h6>Unique to File 1:</h6> <p>${data.compare_info.unique_to_file_1.join(', ')}</p>
                        <h6>Unique to File 2:</h6> <p>${data.compare_info.unique_to_file_2.join(', ')}</p>
                        <h6>Example Numeric Insight (roll_no):</h6> <pre>${JSON.stringify(data.compare_info.roll_no_mean_comparison || 'N/A', null, 2)}</pre>
                    `;
                    document.getElementById('row-comparison-table').innerHTML = '';

                // --- Merge Result ---
                } else {
                    comparisonResultsDiv.style.display = 'none';
                    dataTableSection.style.display = 'block';
                    document.getElementById('visualizations').style.display = 'block';
                    document.getElementById('chatbot-container').style.display = 'block';
                    
                    document.getElementById('story-text').innerHTML = data.story;
                    
                    if (data.table_data && data.columns) {
                        // *** FIX APPLIED HERE ***
                        initializeDataTable(data.table_data, data.columns);
                        
                        // Store columns globally for chart generation
                        window.availableDataColumns = data.columns || [];
                        updateColumnLists();
                        
                        document.getElementById('info-text').innerText = data.merge_info.info || 'Files merged successfully!';
                        infoSection.style.display = 'block';
                    } else {
                        throw new Error('Merged data is empty or corrupted.');
                    }
                }
                errorSection.style.display = 'none';
            }
        } catch (error) {
            console.error('Final Submission Error:', error);
            errorSection.style.display = 'block';
            document.getElementById('error-text').innerText = `A network/processing error occurred: ${error.message}`;
            resultsSection.style.display = 'none';
        } finally {
            uploadButton.disabled = false;
            uploadButton.textContent = 'Upload & Analyze';
        }
    });

    // --- Merge Option Handlers ---
    function updateMergeUI() {
        if (mergeOption.value === 'merge') {
            mergeTypeOptions.style.display = 'block';
        } else {
            mergeTypeOptions.style.display = 'none';
        }

        if (mergeType.value === 'horizontal' && mergeOption.value === 'merge') {
            keyColumnOption.style.display = 'block';
        } else {
            keyColumnOption.style.display = 'none';
        }
    }
    
    mergeOption.addEventListener('change', updateMergeUI);
    mergeType.addEventListener('change', updateMergeUI);
    updateMergeUI();

    // --- Chat form submission (remains unchanged) ---
    document.getElementById('chat-form').addEventListener('submit', async function (event) {
        // ... (Your chat form submission logic here) ...
        event.preventDefault();
        const chatInput = document.getElementById('chat-input');
        const chatBox = document.getElementById('chat-box');
        const userQuery = chatInput.value;

        if (userQuery.trim() === '') return;

        const userMessageDiv = document.createElement('div');
        userMessageDiv.innerHTML = `<p class="user-message"><strong>You:</strong> ${userQuery}</p>`;
        chatBox.appendChild(userMessageDiv);
        chatInput.value = '';

        const loadingDiv = document.createElement('div');
        loadingDiv.className = 'loading bot-message';
        loadingDiv.innerHTML = `<p><strong>Bot:</strong> Thinking...</p>`;
        chatBox.appendChild(loadingDiv);

        try {
            const response = await fetch('/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ query: userQuery }),
            });
            const data = await response.json();
            chatBox.removeChild(loadingDiv);

            const botMessageDiv = document.createElement('div');
            let botResponseText = data.response;

            if (data.plot_data) {
                const plotId = `plot-${Date.now()}`;
                botResponseText += `<div id="${plotId}" style="width: 100%; height: 400px;"></div>`;
                botMessageDiv.innerHTML = `<p class="bot-message"><strong>Bot:</strong> ${botResponseText}</p>`;
                chatBox.appendChild(botMessageDiv);

                const plotConfig = { responsive: true, displayModeBar: true, modeBarButtonsToRemove: ['pan2d', 'lasso2d'], displaylogo: false };

                Plotly.newPlot(plotId, data.plot_data.data, data.plot_data.layout, plotConfig);

                const currentTheme = html.getAttribute('data-theme');
                const layoutUpdate = getPlotlyLayoutForTheme(currentTheme);
                Plotly.relayout(plotId, layoutUpdate);
            } else {
                botMessageDiv.innerHTML = `<p class="bot-message"><strong>Bot:</strong> ${botResponseText}</p>`;
                chatBox.appendChild(botMessageDiv);
            }
        } catch (error) {
            console.error('Chat error:', error);
            chatBox.removeChild(loadingDiv);
            const errorMessageDiv = document.createElement('div');
            errorMessageDiv.innerHTML = `<p class="error-message"><strong>Bot:</strong> Sorry, I encountered an error: ${error.message}</p>`;
            chatBox.appendChild(errorMessageDiv);
        }

        chatBox.scrollTop = chatBox.scrollHeight;
    });

    // ====== VISUALIZATION SECTION (remains unchanged) ======
    const chartButtons = document.querySelectorAll('.chart-type-btn');
    const columnSelection = document.getElementById('column-selection');
    const availableColumns = document.getElementById('available-columns');
    const selectedColumns = document.getElementById('selected-columns');
    const generateChartBtn = document.getElementById('generate-chart-btn');
    const resetColumnsBtn = document.getElementById('reset-columns-btn');
    const chartResult = document.getElementById('chart-result');
    const chartDisplay = document.getElementById('chart-display');
    let draggedItem = null;
    let selectedChartType = null;

    chartButtons.forEach(button => {
        button.addEventListener('click', () => {
            selectedChartType = button.id.replace('-btn', '').toLowerCase().trim();
            chartButtons.forEach(btn => btn.classList.remove('active'));
            button.classList.add('active');
            columnSelection.style.display = 'block';
            updateColumnLists();
        });
    });

    function updateColumnLists() {
        availableColumns.innerHTML = '';
        if (!window.availableDataColumns || window.availableDataColumns.length === 0) {
            availableColumns.innerHTML = '<p style="color: var(--light-text-color);">No columns available. Please upload data first.</p>';
            generateChartBtn.style.display = 'none';
            resetColumnsBtn.style.display = 'none';
            return;
        }

        window.availableDataColumns.forEach(col => {
            if (!selectedColumns.querySelector(`.column-item[data-column="${col}"]`)) {
                const div = document.createElement('div');
                div.className = 'column-item';
                div.setAttribute('data-column', col);
                div.draggable = true;
                div.textContent = col;

                div.style.cssText = `
                    color: white !important;
                    font-weight: 600;
                    text-shadow: 0 1px 2px rgba(0,0,0,0.3);
                    z-index: 10;
                    position: relative;
                `;

                div.addEventListener('dragstart', handleDragStart);
                availableColumns.appendChild(div);
            }
        });
        updateGenerateButtonVisibility();
    }

    function handleDragStart(e) {
        draggedItem = e.target;
        e.dataTransfer.setData('text/plain', draggedItem.getAttribute('data-column'));
    }

    availableColumns.addEventListener('dragover', (e) => {
        e.preventDefault();
        availableColumns.classList.add('drag-over');
    });

    availableColumns.addEventListener('dragleave', () => {
        availableColumns.classList.remove('drag-over');
    });

    availableColumns.addEventListener('drop', (e) => {
        e.preventDefault();
        availableColumns.classList.remove('drag-over');
        if (draggedItem && selectedColumns.contains(draggedItem)) {
            availableColumns.appendChild(draggedItem);
            updateColumnLists();
            updateGenerateButtonVisibility();
        }
    });

    selectedColumns.addEventListener('dragover', (e) => {
        e.preventDefault();
        selectedColumns.classList.add('drag-over');
    });

    selectedColumns.addEventListener('dragleave', () => {
        selectedColumns.classList.remove('drag-over');
    });

    selectedColumns.addEventListener('drop', (e) => {
        e.preventDefault();
        selectedColumns.classList.remove('drag-over');
        if (draggedItem && !selectedColumns.querySelector(`.column-item[data-column="${draggedItem.getAttribute('data-column')}"]`)) {
            const newItem = document.createElement('div');
            newItem.className = 'column-item';
            newItem.setAttribute('data-column', draggedItem.getAttribute('data-column'));
            newItem.textContent = draggedItem.getAttribute('data-column');
            newItem.draggable = true;

            newItem.style.cssText = `
                color: white !important;
                font-weight: 600;
                text-shadow: 0 1px 2px rgba(0,0,0,0.3);
                z-index: 10;
                position: relative;
            `;

            newItem.addEventListener('dragstart', handleDragStart);

            const deleteBtn = document.createElement('span');
            deleteBtn.className = 'delete-btn';
            deleteBtn.textContent = '×';
            deleteBtn.style.cssText = `
                cursor: pointer;
                font-weight: bold;
                color: white !important;
                background: rgba(255, 255, 255, 0.2);
                border-radius: 50%;
                width: 24px;
                height: 24px;
                display: flex;
                align-items: center;
                justify-content: center;
                transition: background-color 0.2s;
                font-size: 1.1rem;
                z-index: 11;
                margin-left: 10px;
            `;

            deleteBtn.addEventListener('click', () => {
                newItem.remove();
                updateColumnLists();
                updateGenerateButtonVisibility();
            });

            newItem.appendChild(deleteBtn);
            selectedColumns.appendChild(newItem);
            updateColumnLists();
            updateGenerateButtonVisibility();
        }
    });

    resetColumnsBtn.addEventListener('click', () => {
        selectedColumns.innerHTML = '';
        updateColumnLists();
        updateGenerateButtonVisibility();
    });

    function updateGenerateButtonVisibility() {
        const hasColumns = selectedColumns.children.length > 0;
        const hasChartType = !!selectedChartType;
        generateChartBtn.style.display = hasColumns && hasChartType ? 'inline-block' : 'none';
        resetColumnsBtn.style.display = hasColumns ? 'inline-block' : 'none';
    }

    generateChartBtn.addEventListener('click', async () => {
        const selectedCols = Array.from(selectedColumns.children).map(col =>
            col.getAttribute('data-column')
        );

        if (!selectedChartType) { alert('Please select a chart type first.'); return; }
        if (selectedCols.length < 1) { alert('Please select at least one column.'); return; }

        chartDisplay.innerHTML = `<div class="text-center"><div class="spinner-border text-primary" role="status"><span class="visually-hidden">Loading...</span></div><p class="mt-2">Generating chart...</p></div>`;
        chartResult.style.display = 'block';

        try {
            const response = await fetch('/generate_chart', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ plot_type: selectedChartType, selected_cols: selectedCols }),
            });

            if (!response.ok) { throw new Error(`HTTP error! Status: ${response.status}`); }

            const data = await response.json();

            if (data.error) {
                chartDisplay.innerHTML = `<div class="alert alert-danger">${data.error}</div>`;
            } else {
                const plotId = `plot-${Date.now()}`;
                chartDisplay.innerHTML = `<div id="${plotId}" style="width: 100%; height: 450px;"></div>`;
                if (!data.plot_data || !data.plot_data.data || !data.plot_data.layout) {
                    throw new Error('Invalid plot data received from server');
                }

                const plotConfig = { responsive: true, displayModeBar: true, modeBarButtonsToRemove: ['pan2d', 'lasso2d'], displaylogo: false };
                const plotElement = document.getElementById(plotId);
                if (!plotElement) { throw new Error('Could not find plot element in DOM'); }

                Plotly.newPlot(plotId, data.plot_data.data, data.plot_data.layout, plotConfig);

                const currentTheme = html.getAttribute('data-theme');
                const layoutUpdate = getPlotlyLayoutForTheme(currentTheme);
                Plotly.relayout(plotId, layoutUpdate);
            }
        } catch (error) {
            console.error('Chart generation error:', error);
            chartDisplay.innerHTML = `<div class="alert alert-danger">Error generating chart: ${error.message}</div>`;
        }
    });

    document.getElementById('reset-visualization-btn').addEventListener('click', () => {
        selectedChartType = null;
        chartButtons.forEach(btn => btn.classList.remove('active'));
        selectedColumns.innerHTML = '';
        columnSelection.style.display = 'none';
        chartResult.style.display = 'none';
        updateColumnLists();
    });
});