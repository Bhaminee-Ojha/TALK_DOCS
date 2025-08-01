document.addEventListener('DOMContentLoaded', () => {
    // Get references to HTML elements
    const uploadForm = document.getElementById('uploadForm');
    const fileInput = document.getElementById('fileInput');
    const uploadButton = document.getElementById('uploadButton');
    const loadingDiv = document.getElementById('loading');
    const resultDiv = document.getElementById('result');
    const extractedTextarea = document.getElementById('extractedText');
    const audioPlayer = document.getElementById('audioPlayer');
    const errorResult = document.getElementById('errorResult');
    const copyTextButton = document.getElementById('copyTextButton');
    const newUploadButton = document.getElementById('newUploadButton');
    const downloadTextButton = document.getElementById('downloadTextButton');
    const targetLanguageSelect = document.getElementById('targetLanguage');
    const dropZone = document.getElementById('dropZone');

    // NEW: Reference for summarization radio buttons
    const summarizeOptionRadios = document.querySelectorAll('input[name="summarize_option"]');

    // Function to reset the UI for a new upload
    const resetUI = () => {
        fileInput.value = ''; // Clear selected file
        targetLanguageSelect.value = 'en'; // Reset language dropdown to default English
        // Reset summarization option to 'Full Text'
        document.getElementById('fullText').checked = true;
        
        loadingDiv.classList.add('hidden');
        resultDiv.classList.add('hidden');
        errorResult.classList.add('hidden');
        extractedTextarea.value = '';
        audioPlayer.src = '';
        audioPlayer.pause(); // Stop any playing audio
        audioPlayer.load(); // Reset audio player
        dropZone.classList.remove('highlight'); // Remove highlight if present
    };

    // Add event listener for the form submission
    uploadForm.addEventListener('submit', async (event) => {
        event.preventDefault(); // Prevent default form submission (stops page reload)

        dropZone.classList.remove('highlight'); 

        // Get the selected file
        const file = fileInput.files[0];
        if (!file) {
            alert('Please select a file to upload.');
            return; // Stop if no file is selected
        }

        // --- UI State before processing ---
        loadingDiv.classList.remove('hidden');
        resultDiv.classList.add('hidden');
        errorResult.classList.add('hidden');
        extractedTextarea.value = '';
        audioPlayer.src = '';
        audioPlayer.pause();

        console.log('--- Processing started: Loading div should now be visible. ---');

        // Prepare form data for sending the file to the server
        const formData = new FormData();
        formData.append('file', file);
        formData.append('target_language', targetLanguageSelect.value);

        // NEW: Get selected summarization option
        let selectedSummarizeOption = 'full';
        for (const radio of summarizeOptionRadios) {
            if (radio.checked) {
                selectedSummarizeOption = radio.value;
                break;
            }
        }
        formData.append('summarize_option', selectedSummarizeOption);


        try {
            const response = await fetch('/upload', {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (response.ok) {
                extractedTextarea.value = data.extracted_text;
                audioPlayer.src = data.audio_url;
                audioPlayer.load();
                audioPlayer.play();

                resultDiv.classList.remove('hidden');
                console.log('--- Processing successful: Result div should now be visible. ---');
            } else {
                errorResult.textContent = data.error || 'An unknown error occurred.';
                errorResult.classList.remove('hidden');
                console.log('--- Processing failed: Server returned an error. ---');
            }
        } catch (error) {
            console.error('Fetch error:', error);
            errorResult.textContent = 'Network error or server unreachable. Please try again.';
            errorResult.classList.remove('hidden');
            console.log('--- Network error or client-side issue. ---');
        } finally {
            loadingDiv.classList.add('hidden');
            console.log('--- Processing finished: Loading div should now be HIDDEN. ---');
        }
    });

    // Drag and Drop Event Listeners (Existing)
    ;['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
        dropZone.addEventListener(eventName, preventDefaults, false);
    });

    function preventDefaults (e) {
        e.preventDefault();
        e.stopPropagation();
    }

    dropZone.addEventListener('dragenter', () => dropZone.classList.add('highlight'), false);
    dropZone.addEventListener('dragover', () => dropZone.classList.add('highlight'), false);
    dropZone.addEventListener('dragleave', () => dropZone.classList.remove('highlight'), false);
    dropZone.addEventListener('drop', handleDrop, false);

    function handleDrop(e) {
        dropZone.classList.remove('highlight');
        const dt = e.dataTransfer;
        const files = dt.files;

        if (files.length > 0) {
            fileInput.files = files;
            // Optionally, trigger form submission automatically or keep manual button click
            // uploadForm.submit();
        }
    }

    // Copy Text button (Existing)
    copyTextButton.addEventListener('click', () => {
        extractedTextarea.select();
        document.execCommand('copy');
        alert('Text copied to clipboard!');
    });

    // Download Text button (Existing)
    downloadTextButton.addEventListener('click', () => {
        const textToDownload = extractedTextarea.value;
        if (!textToDownload) {
            alert("No text to download!");
            return;
        }

        const blob = new Blob([textToDownload], { type: 'text/plain' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'extracted_text.txt';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    });

    // New Upload button (Existing)
    newUploadButton.addEventListener('click', () => {
        resetUI();
    });
});
