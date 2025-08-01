import os
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from PIL import Image
import pytesseract
from gtts import gTTS
import fitz # PyMuPDF
import docx # for .docx files
import csv  # for .csv files (built-in)
from langdetect import detect, DetectorFactory
from googletrans import Translator, LANGUAGES
import io # for handling image data in memory for PDF OCR
import nltk # NEW for summarization
from nltk.corpus import stopwords
from nltk.tokenize import sent_tokenize, word_tokenize
from collections import defaultdict # NEW for summarization

# Ensure consistency in language detection results
DetectorFactory.seed = 0

app = Flask(__name__)

# Configure upload and audio directories
UPLOAD_FOLDER = 'uploaded_files'
AUDIO_OUTPUT_FOLDER = 'audio_output'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf', 'doc', 'docx', 'txt', 'csv'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['AUDIO_OUTPUT_FOLDER'] = AUDIO_OUTPUT_FOLDER

# Create directories if they don't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(AUDIO_OUTPUT_FOLDER, exist_ok=True)

# Initialize Translator with specific service URLs for better stability
translator = Translator(service_urls=[
    'translate.google.com',
    'translate.google.co.kr',
    'translate.google.ru',
])

# --- Helper Functions ---

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_image(image_path):
    """Extracts text from an image using Tesseract."""
    try:
        # For Windows users, you might need to specify the tesseract_cmd path:
        # pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        
        img = Image.open(image_path)
        text = pytesseract.image_to_string(img)
        return text
    except Exception as e:
        print(f"Error during image OCR: {e}")
        return None

def extract_text_from_pdf(pdf_path):
    """
    Extracts text from a PDF. It first tries direct text extraction.
    If that yields little or no text (suggesting a scanned PDF),
    it falls back to performing OCR on each page.
    """
    text = ""
    try:
        doc = fitz.open(pdf_path)
        extracted_text_direct = ""
        for page_num in range(doc.page_count):
            page = doc.load_page(page_num)
            extracted_text_direct += page.get_text() # Accumulate text
        
        # Check if direct extraction yields enough text (e.g., more than 50 characters)
        if len(extracted_text_direct.strip()) > 50:
            print("Direct PDF text extraction successful.")
            doc.close()
            return extracted_text_direct
        else:
            print("Direct PDF text extraction yielded sparse text. Attempting OCR on PDF pages.")
            full_ocr_text = []
            for page_num in range(doc.page_count):
                page = doc.load_page(page_num)
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                img_bytes = pix.pil_tobytes(format="PNG")
                img = Image.open(io.BytesIO(img_bytes))

                page_text = pytesseract.image_to_string(img)
                full_ocr_text.append(page_text)
            
            doc.close()
            text = "\n".join(full_ocr_text)
            if not text.strip():
                print("OCR on PDF pages also returned empty text.")
                return extracted_text_direct
            return text
            
    except Exception as e:
        print(f"Error during PDF text extraction (direct or OCR fallback): {e}")
        return None

def extract_text_from_word_docx(docx_path):
    """Extracts text from a .docx file."""
    text = ""
    try:
        document = docx.Document(docx_path)
        for paragraph in document.paragraphs:
            text += paragraph.text + "\n"
        return text
    except Exception as e:
        print(f"Error during DOCX text extraction: {e}")
        return None

def extract_text_from_csv(csv_path):
    """Extracts text from a .csv file."""
    text = ""
    try:
        with open(csv_path, 'r', encoding='utf-8') as file:
            reader = csv.reader(file)
            for row in reader:
                text += ", ".join(row) + "\n"
        return text
    except Exception as e:
        print(f"Error during CSV text extraction: {e}")
        return None

def extract_text_from_txt(txt_path):
    """Extracts text from a .txt file."""
    try:
        with open(txt_path, 'r', encoding='utf-8') as file:
            text = file.read()
        return text
    except Exception as e:
        print(f"Error during TXT text extraction: {e}")
        return None

def detect_language(text):
    """Detects the language of the provided text."""
    if not text.strip():
        return 'en'
    try:
        lang = detect(text)
        print(f"Detected source language: {lang}")
        return lang
    except Exception as e:
        print(f"Could not detect source language, defaulting to 'en': {e}")
        return 'en'

def translate_text(text, dest_lang='en'):
    """Translates text to the destination language using googletrans."""
    if not text.strip():
        print("No text to translate, returning empty string.")
        return ""
    try:
        translated = translator.translate(text, dest=dest_lang)
        if translated and hasattr(translated, 'text'):
            print(f"Original text (first 100 chars): {text[:100].strip()}...")
            print(f"Translated to {dest_lang} (first 100 chars): {translated.text[:100].strip()}...")
            return translated.text
        else:
            print(f"Translation returned unexpected result for dest_lang='{dest_lang}'.")
            return text
    except Exception as e:
        print(f"Error during translation to {dest_lang}: {e}")
        print("Translation failed, returning original text.")
        return text

def summarize_text(text, language='english', num_sentences=3): # NEW Summarization function
    """
    Performs a basic extractive summarization based on word frequency.
    """
    if not text or not text.strip():
        return "No text available to summarize."
    
    try:
        sentences = sent_tokenize(text, language=language)
        if len(sentences) <= num_sentences:
            return text # Return full text if it's already short

        # Create a frequency table of words
        word_frequencies = defaultdict(int)
        # Ensure stopwords are available for the detected language
        # NLTK stopwords may not cover all languages supported by langdetect/gTTS
        try:
            stop_words = set(stopwords.words(language))
        except OSError:
            print(f"Stopwords for '{language}' not found, using English stopwords.")
            stop_words = set(stopwords.words('english')) # Fallback to English stopwords

        for i, sentence in enumerate(sentences):
            # Clean and tokenize words
            words = [word.lower() for word in word_tokenize(sentence) if word.isalnum()] # Only alphanumeric
            for word in words:
                if word not in stop_words:
                    word_frequencies[word] += 1
        
        # Calculate scores for sentences
        sentence_scores = defaultdict(int)
        for i, sentence in enumerate(sentences):
            for word in word_tokenize(sentence.lower()):
                if word in word_frequencies:
                    sentence_scores[i] += word_frequencies[word]
        
        # Sort sentences by score and pick top N
        ranked_sentences = sorted(sentence_scores.items(), key=lambda x: x[1], reverse=True)
        
        # Get the top N sentences and maintain original order
        summary_sentences_indices = [idx for idx, score in ranked_sentences[:num_sentences]]
        summary_sentences_indices.sort() # Sort to maintain original order
        
        summary = [sentences[idx] for idx in summary_sentences_indices]
        return " ".join(summary)
    
    except Exception as e:
        print(f"Error during summarization: {e}")
        return "Could not generate summary."


def convert_text_to_speech(text, output_filename="output.mp3", lang='en'):
    """Converts text to speech using gTTS."""
    try:
        tts = gTTS(text=text, lang=lang, slow=False) # Use specified language
        output_path = os.path.join(app.config['AUDIO_OUTPUT_FOLDER'], output_filename)
        tts.save(output_path)
        return output_path
    except Exception as e:
        print(f"Error during TTS conversion for language '{lang}': {e}")
        return None

# --- Flask Routes ---

@app.route('/')
def index():
    """Renders the main upload page."""
    supported_langs = {code: name.capitalize() for code, name in LANGUAGES.items()}
    gtts_good_quality_langs = {
        'en': 'English', 'fr': 'French', 'es': 'Spanish', 'de': 'German',
        'it': 'Italian', 'ja': 'Japanese', 'ko': 'Korean', 'zh-cn': 'Chinese (Mandarin)',
        'hi': 'Hindi', 'ar': 'Arabic', 'ru': 'Russian', 'pt': 'Portuguese',
        'bn': 'Bengali', 'gu': 'Gujarati', 'kn': 'Kannada', 'ml': 'Malayalam',
        'mr': 'Marathi', 'ta': 'Tamil', 'te': 'Telugu', 'ur': 'Urdu'
    }
    
    display_languages = {}
    for code, name in sorted(gtts_good_quality_langs.items(), key=lambda item: item[1]):
        display_languages[code] = name
    
    for code, name in sorted(supported_langs.items(), key=lambda item: item[1]):
        if code not in display_languages:
            display_languages[code] = name

    return render_template('index.html', languages=display_languages)


@app.route('/upload', methods=['POST'])
def upload_file():
    """Handles file upload, text extraction, language detection, and TTS conversion."""
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    
    file = request.files['file']
    target_language = request.form.get('target_language', 'en')
    # NEW: Get summarization preference
    summarize_option = request.form.get('summarize_option', 'full') # 'full' or 'summary'
    
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': f"Invalid file type. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

    filename = secure_filename(file.filename)
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(file_path)

    extracted_text = ""
    file_extension = filename.rsplit('.', 1)[1].lower()

    if file_extension in ['jpg', 'jpeg', 'png']:
        extracted_text = extract_text_from_image(file_path)
    elif file_extension == 'pdf':
        extracted_text = extract_text_from_pdf(file_path) 
    elif file_extension == 'docx':
        extracted_text = extract_text_from_word_docx(file_path)
    elif file_extension == 'csv':
        extracted_text = extract_text_from_csv(file_path)
    elif file_extension == 'txt':
        extracted_text = extract_text_from_txt(file_path)
    
    if not extracted_text:
        return jsonify({'error': f'Could not extract text from the {file_extension.upper()} document. Please ensure it contains readable text.'}), 500
    
    source_lang = detect_language(extracted_text)

    # Perform translation if target language is different from detected source
    current_text_for_display_and_tts = extracted_text
    if target_language and target_language != source_lang:
        print(f"Attempting to translate from {source_lang} to {target_language}...")
        current_text_for_display_and_tts = translate_text(extracted_text, dest_lang=target_language)
        if not current_text_for_display_and_tts:
            current_text_for_display_and_tts = extracted_text
            print(f"Translation failed or returned empty, using original text for TTS and display.")
    elif target_language == source_lang:
        print(f"Source language '{source_lang}' matches target language '{target_language}', no translation performed.")
    else:
        print(f"No specific target language provided or logic condition not met for translation. Using original text.")

    # NEW: Apply summarization if requested
    final_text_for_output = current_text_for_display_and_tts
    if summarize_option == 'summary':
        # Need to map language codes for NLTK (e.g., 'zh-cn' -> 'chinese')
        nltk_lang_map = {
            'en': 'english', 'fr': 'french', 'es': 'spanish', 'de': 'german',
            'it': 'italian', 'ja': 'japanese', 'ko': 'korean', 'zh-cn': 'chinese',
            'hi': 'hindi', 'ar': 'arabic', 'ru': 'russian', 'pt': 'portuguese',
            'bn': 'bengali', 'gu': 'gujarati', 'kn': 'kannada', 'ml': 'malayalam',
            'mr': 'marathi', 'ta': 'tamil', 'te': 'telugu', 'ur': 'urdu'
        }
        # Use target_language for summarization to ensure stopwords are relevant
        summary_lang = nltk_lang_map.get(target_language, 'english') # Default to english if not found
        print(f"Generating summary in {summary_lang}...")
        final_text_for_output = summarize_text(current_text_for_display_and_tts, language=summary_lang, num_sentences=5) # 5 sentences for summary


    # Limit text length for gTTS if it's too long (gTTS has some limitations)
    if len(final_text_for_output) > 4000:
        print(f"Truncating text from {len(final_text_for_output)} to 4000 characters for TTS.")
        final_text_for_output = final_text_for_output[:4000] + "\n\n(Text truncated for speech synthesis...)"

    audio_filename = f"{os.path.splitext(filename)[0]}_{target_language}_audio.mp3"
    audio_path = convert_text_to_speech(final_text_for_output, audio_filename, lang=target_language)

    if not audio_path:
        return jsonify({'error': 'Could not convert text to speech.'}), 500

    return jsonify({
        'extracted_text': final_text_for_output, # This is the final (translated/summarized) text
        'audio_url': f'/audio/{audio_filename}'
    })

@app.route('/audio/<filename>')
def serve_audio(filename):
    """Serves the generated audio file."""
    return send_from_directory(app.config['AUDIO_OUTPUT_FOLDER'], filename)

if __name__ == '__main__':
    app.run(debug=True, port=5001)


