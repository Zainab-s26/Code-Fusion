import streamlit as st
import fitz  # PyMuPDF
import re
import tempfile
import os

# For offline TTS (optional)
try:
    import pyttsx3
    TTS_ENGINE = "pyttsx3"
except ImportError:
    TTS_ENGINE = None

# Page config
st.set_page_config(page_title="StudyMate", page_icon="📚", layout="wide")

# Initialize session state
if 'document_text' not in st.session_state:
    st.session_state.document_text = ""
if 'current_answer' not in st.session_state:
    st.session_state.current_answer = ""
if 'current_question' not in st.session_state:
    st.session_state.current_question = ""
if 'processed_sentences' not in st.session_state:
    st.session_state.processed_sentences = []
if 'question_counter' not in st.session_state:
    st.session_state.question_counter = 0

def extract_text_from_pdf(uploaded_file):
    """Extract text from PDF with robust error handling"""
    try:
        file_bytes = uploaded_file.getvalue()
        pdf_document = fitz.open(stream=file_bytes, filetype="pdf")
        
        text = ""
        for page_num in range(len(pdf_document)):
            page = pdf_document[page_num]
            page_text = page.get_text()
            text += page_text + "\n"
        
        pdf_document.close()
        
        if len(text.strip()) < 20:
            return None
        
        return text.strip()
        
    except Exception as e:
        st.error(f"PDF processing error: {e}")
        return None

def preprocess_document(text):
    """Preprocess document into sentences"""
    # Clean the text
    text = re.sub(r'\n+', ' ', text)  # Replace newlines with spaces
    text = re.sub(r'\s+', ' ', text)   # Multiple spaces to single
    
    # Split into sentences using simple regex
    sentences = re.split(r'(?<=[.!?])\s+', text)
    
    # Clean and filter sentences
    clean_sentences = []
    for sentence in sentences:
        sentence = sentence.strip()
        if len(sentence) > 15:  # Filter very short sentences
            clean_sentences.append(sentence)
    
    return clean_sentences

def extract_keywords(question):
    """Extract keywords from question"""
    # Common stop words
    stop_words = {
        'what', 'is', 'are', 'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 
        'at', 'to', 'for', 'of', 'with', 'by', 'how', 'why', 'when', 'where', 
        'who', 'which', 'can', 'will', 'do', 'does', 'did', 'has', 'have', 
        'had', 'this', 'that', 'these', 'those', 'define', 'explain', 
        'describe', 'summarize', 'list', 'tell', 'me', 'about'
    }
    
    # Remove common question phrases
    question_clean = question.lower()
    question_clean = re.sub(r'\b(what is|what are|define|explain|describe|how does|why does|summarize|list|tell me about)\b', '', question_clean)
    
    # Extract words
    words = re.findall(r'\b[a-zA-Z]+\b', question_clean)
    
    # Filter keywords
    keywords = [word for word in words if word.lower() not in stop_words and len(word) > 2]
    
    return keywords

def classify_question_type(question):
    """Classify the type of question"""
    question_lower = question.lower().strip()
    
    # Summary questions (check first - most important)
    summary_phrases = ['summarize', 'summary', 'summarise', 'overview', 'main points', 'key points', 'brief', 'gist', 'what is this document about', 'what does this document discuss']
    if any(phrase in question_lower for phrase in summary_phrases):
        return 'summary'
    
    # Definition questions
    if any(phrase in question_lower for phrase in ['what is', 'what are', 'define', 'definition', 'meaning']):
        return 'definition'
    
    # Explanation questions
    if any(phrase in question_lower for phrase in ['explain', 'how does', 'how do', 'why', 'describe']):
        return 'explanation'
    
    # List questions
    if any(phrase in question_lower for phrase in ['list', 'types', 'kinds', 'examples', 'steps']):
        return 'list'
    
    # Comparison questions
    if any(phrase in question_lower for phrase in ['difference', 'compare', 'contrast', 'versus', 'vs']):
        return 'comparison'
    
    return 'factual'

def find_relevant_sentences(sentences, keywords, question_type):
    """Find sentences that directly answer the question"""
    if not keywords:
        return sentences[:3]
    
    # Create different search strategies based on question type
    if question_type == 'definition':
        return find_definition_sentences(sentences, keywords)
    elif question_type == 'summary':
        return find_summary_sentences(sentences, keywords)
    elif question_type == 'explanation':
        return find_explanation_sentences(sentences, keywords)
    elif question_type == 'list':
        return find_list_sentences(sentences, keywords)
    else:
        return find_factual_sentences(sentences, keywords)

def find_definition_sentences(sentences, keywords):
    """Find sentences that define the key terms"""
    main_keyword = keywords[0] if keywords else ""
    definition_sentences = []
    
    for sentence in sentences:
        sentence_lower = sentence.lower()
        keyword_lower = main_keyword.lower()
        
        # Look for explicit definition patterns
        definition_patterns = [
            f"{keyword_lower} is ",
            f"{keyword_lower} are ",
            f"{keyword_lower} refers to ",
            f"{keyword_lower} means ",
            f"{keyword_lower} can be defined as ",
            f"definition of {keyword_lower}",
            f"{keyword_lower}:",
            f"what is {keyword_lower}",
            f"{keyword_lower} - ",
            f"a {keyword_lower} is ",
            f"an {keyword_lower} is "
        ]
        
        for pattern in definition_patterns:
            if pattern in sentence_lower:
                definition_sentences.append((sentence, 100))  # High priority
                break
        else:
            # Also include sentences that contain the keyword and descriptive words
            if keyword_lower in sentence_lower:
                descriptive_words = ['definition', 'concept', 'term', 'process', 'method', 'technique', 'approach']
                if any(word in sentence_lower for word in descriptive_words):
                    definition_sentences.append((sentence, 50))
    
    # Sort by priority and return top matches
    definition_sentences.sort(key=lambda x: x[1], reverse=True)
    return [sent for sent, score in definition_sentences[:3]]

def find_summary_sentences(sentences, keywords):
    """Find sentences for summarization - simplified approach"""
    if not keywords:
        # General document summary
        return simple_document_summary(sentences)
    else:
        # Topic-specific summary
        relevant_sentences = []
        for sentence in sentences:
            sentence_lower = sentence.lower()
            if any(kw.lower() in sentence_lower for kw in keywords):
                relevant_sentences.append(sentence)
        
        if not relevant_sentences:
            return simple_document_summary(sentences)
        
        # Return top relevant sentences
        return " ".join(relevant_sentences[:4])

def simple_document_summary(sentences):
    """Create a simple but effective document summary"""
    if not sentences:
        return "No content available to summarize."
    
    if len(sentences) <= 3:
        return " ".join(sentences)
    
    # Simple approach: take sentences from beginning, middle, and end
    total = len(sentences)
    
    summary_sentences = []
    
    # Take first 2 sentences (usually introduction/context)
    summary_sentences.extend(sentences[:2])
    
    # Take 2 sentences from middle (main content)
    if total > 6:
        mid_start = total // 3
        mid_end = 2 * total // 3
        summary_sentences.extend(sentences[mid_start:mid_start + 2])
    
    # Take last sentence (often conclusion)
    if total > 4:
        summary_sentences.append(sentences[-1])
    
    # Remove duplicates while preserving order
    seen = set()
    unique_sentences = []
    for sentence in summary_sentences:
        if sentence not in seen:
            seen.add(sentence)
            unique_sentences.append(sentence)
    
    # Combine and limit length
    summary = " ".join(unique_sentences[:5])  # Max 5 sentences
    
    # Limit words
    words = summary.split()
    if len(words) > 200:
        summary = " ".join(words[:200]) + "..."
    
    return summary

def find_topic_specific_sentences(sentences, keywords):
    """Find sentences for topic-specific summary"""
    topic_sentences = []
    
    for sentence in sentences:
        sentence_lower = sentence.lower()
        
        # Score based on keyword relevance
        keyword_score = 0
        for keyword in keywords:
            keyword_lower = keyword.lower()
            if keyword_lower in sentence_lower:
                # Count occurrences but give diminishing returns
                count = sentence_lower.count(keyword_lower)
                keyword_score += min(count * 15, 30)  # Cap at 30 points per keyword
        
        if keyword_score == 0:
            continue
        
        # Bonus for informative content about the topic
        informative_words = [
            'definition', 'concept', 'principle', 'theory', 'method', 'process',
            'characteristic', 'feature', 'property', 'advantage', 'benefit',
            'application', 'use', 'purpose', 'function', 'role', 'importance',
            'result', 'effect', 'impact', 'consequence', 'outcome'
        ]
        
        info_bonus = sum(8 for word in informative_words if word in sentence_lower)
        
        total_score = keyword_score + info_bonus
        
        # Prefer sentences of moderate length
        word_count = len(sentence.split())
        if 10 <= word_count <= 40:
            total_score += 5
        
        topic_sentences.append((sentence, total_score))
    
    # Sort and return top sentences
    topic_sentences.sort(key=lambda x: x[1], reverse=True)
    return [sent for sent, score in topic_sentences[:4]]

def find_explanation_sentences(sentences, keywords):
    """Find sentences that explain concepts"""
    explanation_sentences = []
    
    for sentence in sentences:
        sentence_lower = sentence.lower()
        
        # Check if sentence contains keywords
        keyword_matches = sum(1 for kw in keywords if kw.lower() in sentence_lower)
        if keyword_matches == 0:
            continue
        
        priority = keyword_matches * 10
        
        # Look for explanatory patterns
        explanation_patterns = [
            'because', 'since', 'due to', 'as a result of', 'therefore', 'thus',
            'consequently', 'leads to', 'causes', 'results in', 'this means',
            'in other words', 'specifically', 'for instance', 'for example',
            'such as', 'including', 'namely', 'that is', 'i.e.', 'e.g.'
        ]
        
        explanation_bonus = sum(10 for pattern in explanation_patterns if pattern in sentence_lower)
        priority += explanation_bonus
        
        # Process or method indicators
        process_words = ['process', 'method', 'procedure', 'steps', 'approach', 'technique', 'mechanism']
        if any(word in sentence_lower for word in process_words):
            priority += 15
        
        if priority > 10:  # Only include sentences with some explanatory value
            explanation_sentences.append((sentence, priority))
    
    explanation_sentences.sort(key=lambda x: x[1], reverse=True)
    return [sent for sent, score in explanation_sentences[:4]]

def find_list_sentences(sentences, keywords):
    """Find sentences that contain lists or enumerations"""
    list_sentences = []
    
    for sentence in sentences:
        sentence_lower = sentence.lower()
        
        # Check for keyword relevance
        keyword_matches = sum(1 for kw in keywords if kw.lower() in sentence_lower)
        if keyword_matches == 0:
            continue
        
        priority = keyword_matches * 5
        
        # Look for list indicators
        list_patterns = [
            'first', 'second', 'third', 'fourth', 'fifth',
            'next', 'then', 'also', 'additionally', 'furthermore',
            'include', 'includes', 'including', 'such as', 'for example',
            'types of', 'kinds of', 'examples of', 'forms of',
            '1.', '2.', '3.', '4.', '5.',
            'a)', 'b)', 'c)', 'd)', 'e)',
            'namely', 'specifically', 'particularly'
        ]
        
        list_bonus = sum(8 for pattern in list_patterns if pattern in sentence_lower)
        priority += list_bonus
        
        # Enumeration words
        enum_words = ['several', 'various', 'multiple', 'many', 'numerous', 'different']
        if any(word in sentence_lower for word in enum_words):
            priority += 5
        
        if priority > 5:
            list_sentences.append((sentence, priority))
    
    list_sentences.sort(key=lambda x: x[1], reverse=True)
    return [sent for sent, score in list_sentences[:5]]

def find_factual_sentences(sentences, keywords):
    """Find sentences with factual information"""
    factual_sentences = []
    
    for sentence in sentences:
        sentence_lower = sentence.lower()
        
        # Score based on keyword density
        keyword_score = 0
        for keyword in keywords:
            if keyword.lower() in sentence_lower:
                keyword_score += sentence_lower.count(keyword.lower()) * 8
        
        if keyword_score == 0:
            continue
        
        # Prefer sentences with facts, numbers, specific information
        fact_indicators = ['study', 'research', 'found', 'shows', 'indicates', 'demonstrates',
                          'according to', 'evidence', 'data', 'results', 'findings',
                          'percent', '%', 'number', 'amount', 'rate', 'level']
        
        fact_bonus = sum(5 for indicator in fact_indicators if indicator in sentence_lower)
        
        total_score = keyword_score + fact_bonus
        
        if total_score > 8:
            factual_sentences.append((sentence, total_score))
    
    factual_sentences.sort(key=lambda x: x[1], reverse=True)
    return [sent for sent, score in factual_sentences[:3]]

def generate_answer(question, sentences, question_type):
    """Generate precise, direct answers based on question type"""
    keywords = extract_keywords(question)
    
    if not keywords:
        return "Please ask a more specific question with clear topics or terms."
    
    # Find the most relevant sentences for this question type
    relevant_sentences = find_relevant_sentences(sentences, keywords, question_type)
    
    if not relevant_sentences:
        return f"I couldn't find specific information about '{', '.join(keywords)}' in this document."
    
    # Generate targeted answers based on question type
    if question_type == 'definition':
        return generate_definition_answer(relevant_sentences, keywords)
    
    elif question_type == 'summary':
        return generate_summary_answer(relevant_sentences, keywords)
    
    elif question_type == 'explanation':
        return generate_explanation_answer(relevant_sentences, keywords)
    
    elif question_type == 'list':
        return generate_list_answer(relevant_sentences, keywords)
    
    elif question_type == 'comparison':
        return generate_comparison_answer(relevant_sentences, keywords)
    
    else:
        return generate_factual_answer(relevant_sentences, keywords)

def generate_definition_answer(sentences, keywords):
    """Generate a clear definition answer"""
    if not sentences:
        return f"No definition found for '{keywords[0]}' in this document."
    
    # Find the best definition sentence
    best_definition = sentences[0]
    
    # Clean up the definition to be more direct
    main_keyword = keywords[0] if keywords else ""
    
    # If the sentence starts with the keyword, great!
    # Otherwise, try to restructure it
    answer = best_definition
    
    # Add context from additional sentences if needed
    if len(sentences) > 1 and len(answer.split()) < 20:
        for additional_sentence in sentences[1:]:
            if len(answer.split()) + len(additional_sentence.split()) <= 60:
                answer += " " + additional_sentence
            else:
                break
    
    return answer.strip()

def generate_summary_answer(sentences, keywords):
    """Generate a summary - simplified version"""
    if not sentences:
        return "Unable to generate a summary from the available content."
    
    # For summary questions, we bypass the normal sentence finding
    # and go directly to document summarization
    if isinstance(sentences, list) and len(sentences) > 0:
        # This means we got actual sentences, create summary directly
        summary = simple_document_summary(sentences)
        
        # Add a nice intro
        if not summary.lower().startswith(('this', 'the document', 'the text')):
            summary = "This document discusses: " + summary
        
        return summary
    else:
        # If we got a string back from find_summary_sentences, return it
        return sentences

def create_document_summary(sentences):
    """Create a comprehensive document summary"""
    if len(sentences) < 2:
        return sentences[0] if sentences else "Document too short to summarize."
    
    # Organize sentences to tell a coherent story
    intro_sentences = []
    main_content = []
    conclusion_sentences = []
    
    # Categorize sentences based on their likely role
    for sentence in sentences:
        sentence_lower = sentence.lower()
        
        # Introduction indicators
        if any(word in sentence_lower for word in [
            'purpose', 'objective', 'study', 'research', 'paper', 'document',
            'investigate', 'examine', 'explore', 'focus on', 'aim', 'goal'
        ]):
            intro_sentences.append(sentence)
        
        # Conclusion indicators
        elif any(word in sentence_lower for word in [
            'conclusion', 'conclude', 'summary', 'result', 'finding', 'shows',
            'demonstrate', 'therefore', 'thus', 'overall', 'in summary',
            'finally', 'ultimately', 'consequently'
        ]):
            conclusion_sentences.append(sentence)
        
        # Main content
        else:
            main_content.append(sentence)
    
    # Build summary with logical flow
    summary_parts = []
    total_words = 0
    max_words = 150
    
    # Add introduction (1-2 sentences)
    for sentence in intro_sentences[:2]:
        if total_words + len(sentence.split()) <= max_words:
            summary_parts.append(sentence)
            total_words += len(sentence.split())
        else:
            break
    
    # Add main content (2-3 sentences)
    for sentence in main_content[:3]:
        if total_words + len(sentence.split()) <= max_words:
            summary_parts.append(sentence)
            total_words += len(sentence.split())
        else:
            break
    
    # Add conclusion (1 sentence)
    for sentence in conclusion_sentences[:1]:
        if total_words + len(sentence.split()) <= max_words:
            summary_parts.append(sentence)
            total_words += len(sentence.split())
        else:
            break
    
    # If we don't have enough structured content, use the best sentences
    if len(summary_parts) < 2:
        summary_parts = sentences[:4]
    
    # Create coherent summary
    summary = " ".join(summary_parts)
    
    # Clean up and format
    summary = re.sub(r'\s+', ' ', summary).strip()
    
    # Add a brief intro if the summary seems to jump into details
    if summary and not any(summary.lower().startswith(word) for word in [
        'this', 'the document', 'the study', 'the research', 'the paper'
    ]):
        summary = f"This document discusses {summary}"
    
    return summary

def create_topic_summary(sentences, keywords):
    """Create a focused summary about specific topics"""
    if not sentences:
        return f"No information found about {', '.join(keywords)} in this document."
    
    # Build topic-focused summary
    summary_parts = []
    total_words = 0
    max_words = 120
    
    # Add context about what we're summarizing
    topic_intro = f"Regarding {', '.join(keywords)}: "
    
    for sentence in sentences:
        sentence_words = len(sentence.split())
        if total_words + sentence_words <= max_words:
            summary_parts.append(sentence.strip())
            total_words += sentence_words
        else:
            # Try to add a partial sentence if it fits
            remaining_words = max_words - total_words
            if remaining_words > 10:
                words = sentence.split()[:remaining_words]
                partial = ' '.join(words) + '...'
                summary_parts.append(partial)
            break
    
    if not summary_parts:
        return sentences[0]
    
    summary = " ".join(summary_parts)
    
    # Add topic context if the summary doesn't naturally mention the keywords
    summary_lower = summary.lower()
    if not any(kw.lower() in summary_lower for kw in keywords):
        summary = topic_intro + summary
    
    # Clean up formatting
    summary = re.sub(r'\s+', ' ', summary).strip()
    
    return summary

def generate_explanation_answer(sentences, keywords):
    """Generate a detailed explanation"""
    if not sentences:
        return f"No explanation found for '{', '.join(keywords)}' in this document."
    
    explanation_parts = []
    total_words = 0
    max_words = 120
    
    for sentence in sentences:
        sentence_words = len(sentence.split())
        if total_words + sentence_words <= max_words:
            explanation_parts.append(sentence.strip())
            total_words += sentence_words
        else:
            break
    
    if not explanation_parts:
        return sentences[0]
    
    explanation = " ".join(explanation_parts)
    
    # Ensure the explanation flows well
    explanation = re.sub(r'\s+', ' ', explanation).strip()
    
    return explanation

def generate_list_answer(sentences, keywords):
    """Generate a list-based answer"""
    if not sentences:
        return f"No list information found for '{', '.join(keywords)}' in this document."
    
    # Try to identify and format list items
    list_items = []
    
    for sentence in sentences:
        sentence = sentence.strip()
        
        # Check if sentence contains enumeration
        if any(pattern in sentence.lower() for pattern in ['first', 'second', 'third', 'include', 'such as']):
            list_items.append(sentence)
        else:
            list_items.append(sentence)
    
    # Combine into a coherent answer
    if len(list_items) == 1:
        return list_items[0]
    
    answer = " ".join(list_items[:4])  # Limit to 4 sentences
    
    # Clean up the answer
    answer = re.sub(r'\s+', ' ', answer).strip()
    
    return answer

def generate_comparison_answer(sentences, keywords):
    """Generate a comparison answer"""
    comparison_sentences = []
    
    for sentence in sentences:
        sentence_lower = sentence.lower()
        comparison_words = ['difference', 'different', 'compare', 'contrast', 'versus', 'while', 'however', 'but', 'unlike', 'similar']
        
        if any(word in sentence_lower for word in comparison_words):
            comparison_sentences.append(sentence)
    
    if not comparison_sentences:
        return " ".join(sentences[:2])  # Fallback to regular sentences
    
    answer = " ".join(comparison_sentences[:3])
    return re.sub(r'\s+', ' ', answer).strip()

def generate_factual_answer(sentences, keywords):
    """Generate a direct factual answer"""
    if not sentences:
        return f"No information found about '{', '.join(keywords)}' in this document."
    
    # Take the most relevant sentences and combine them
    answer_parts = []
    total_words = 0
    max_words = 80
    
    for sentence in sentences:
        sentence_words = len(sentence.split())
        if total_words + sentence_words <= max_words:
            answer_parts.append(sentence.strip())
            total_words += sentence_words
        else:
            break
    
    if not answer_parts:
        return sentences[0]
    
    answer = " ".join(answer_parts)
    answer = re.sub(r'\s+', ' ', answer).strip()
    
    return answer

def find_answer(document_text, question):
    """Main function to find answer - with debug info"""
    if not document_text or not question:
        return "Please provide both a document and question."
    
    # Process document into sentences if not already done
    if not st.session_state.processed_sentences:
        st.session_state.processed_sentences = preprocess_document(document_text)
    
    sentences = st.session_state.processed_sentences
    
    if not sentences:
        return "Could not process the document properly."
    
    # Classify question and generate answer
    question_type = classify_question_type(question)
    
    # Special handling for summaries
    if question_type == 'summary':
        # For summaries, work directly with all sentences
        return simple_document_summary(sentences)
    
    # For other question types, use the normal process
    answer = generate_answer(question, sentences, question_type)
    
    return answer

def generate_audio_offline(text):
    """Generate audio from text using offline TTS"""
    try:
        if not text or len(text.strip()) < 5:
            return None
        
        if TTS_ENGINE != "pyttsx3":
            return None
        
        # Limit text for audio
        words = text.split()
        if len(words) > 80:
            text = ' '.join(words[:80])
        
        engine = pyttsx3.init()
        
        # Set voice properties
        voices = engine.getProperty('voices')
        if voices:
            engine.setProperty('voice', voices[0].id)
        
        engine.setProperty('rate', 180)
        engine.setProperty('volume', 0.9)
        
        # Generate audio file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as temp_file:
            temp_filename = temp_file.name
        
        engine.save_to_file(text, temp_filename)
        engine.runAndWait()
        
        # Read audio data
        with open(temp_filename, 'rb') as audio_file:
            audio_data = audio_file.read()
        
        # Clean up
        try:
            os.unlink(temp_filename)
        except:
            pass
        
        return audio_data
        
    except Exception as e:
        st.error(f"Audio generation failed: {e}")
        return None

# App Title
st.title("📚 StudyMate - PDF Q&A Assistant")
st.markdown("Upload a PDF and ask questions to get intelligent answers!")

# Layout with columns
col1, col2 = st.columns([1, 1])

with col1:
    st.header("📄 Upload Document")
    
    uploaded_file = st.file_uploader(
        "Choose a PDF file", 
        type=['pdf'],
        help="Upload a text-based PDF document"
    )
    
    if uploaded_file:
        file_size = len(uploaded_file.getvalue()) / (1024 * 1024)
        st.info(f"📄 {uploaded_file.name} ({file_size:.1f} MB)")
        
        if st.session_state.document_text == "":
            with st.spinner("📖 Extracting text from PDF..."):
                extracted_text = extract_text_from_pdf(uploaded_file)
                if extracted_text:
                    st.session_state.document_text = extracted_text
                    st.session_state.processed_sentences = []  # Reset processed sentences
        
        if st.session_state.document_text:
            char_count = len(st.session_state.document_text)
            word_count = len(st.session_state.document_text.split())
            st.success(f"✅ Text extracted successfully!")
            st.info(f"📊 {word_count:,} words, {char_count:,} characters")
            
            with st.expander("👀 Preview Document"):
                preview = st.session_state.document_text[:500] + "..." if len(st.session_state.document_text) > 500 else st.session_state.document_text
                st.text_area("First 500 characters:", preview, height=100, disabled=True)
        else:
            st.error("❌ Could not extract text from PDF")
            st.warning("⚠️ Make sure it's a text-based PDF (not scanned images)")

with col2:
    st.header("❓ Ask Questions")
    
    # Define sample questions at the top level
    sample_questions = [
        "Summarize this document",
        "What is the main topic?", 
        "Explain the key concepts",
        "List the important points"
    ]
    
    if st.session_state.document_text:
        # Sample questions
        st.markdown("**Quick Start - Try these:**")
        
        # Create buttons for sample questions
        cols = st.columns(2)
        for i, sample_q in enumerate(sample_questions):
            if cols[i % 2].button(f"📝 {sample_q}", key=f"sample_{i}"):
                st.session_state.question_counter += 1
                st.session_state.selected_sample = sample_q
    
    # Question input
    question_key = f"question_input_{st.session_state.question_counter}"
    
    # Check if a sample question was selected
    selected_question = ""
    if hasattr(st.session_state, 'selected_sample'):
        selected_question = st.session_state.selected_sample
        # Clear it after using
        del st.session_state.selected_sample
    
    question = st.text_input(
        "What would you like to know?",
        value=selected_question,
        placeholder="e.g., What is machine learning? Summarize the methodology. List the main findings.",
        disabled=not bool(st.session_state.document_text),
        key=question_key
    )

# Answer Section
st.markdown("---")
st.header("💡 Answer")

if st.session_state.document_text and question:
    if st.button("🔍 Get Answer", type="primary", use_container_width=True):
        with st.spinner("🤔 Analyzing your question and finding the best answer..."):
            # Show question type
            q_type = classify_question_type(question)
            st.info(f"🎯 Question type: **{q_type.title()}**")
            
            # Get answer
            answer = find_answer(st.session_state.document_text, question)
            st.session_state.current_answer = answer
            st.session_state.current_question = question

# Display current answer
if st.session_state.current_answer:
    st.markdown("### 📝 Your Answer")
    
    # Display question and answer in nice format
    with st.container():
        st.markdown(f"**❓ Question:** {st.session_state.current_question}")
        st.markdown("**💡 Answer:**")
        st.write(st.session_state.current_answer)
    
    # Audio section
    st.markdown("### 🔊 Listen to Answer")
    
    col_audio1, col_audio2 = st.columns([1, 2])
    
    with col_audio1:
        if TTS_ENGINE:
            if st.button("🎵 Generate Audio", key="audio_btn"):
                with st.spinner("🎙️ Creating audio..."):
                    audio_data = generate_audio_offline(st.session_state.current_answer)
                
                if audio_data:
                    st.success("✅ Audio ready!")
                    st.audio(audio_data, format='audio/wav')
        else:
            st.warning("⚠️ Audio not available")
            st.caption("Install pyttsx3: `pip install pyttsx3`")
    
    with col_audio2:
        if TTS_ENGINE:
            st.info("🎧 Click 'Generate Audio' to hear the answer")
    
    # Clear button
    if st.button("🗑️ Clear Answer", key="clear_btn"):
        st.session_state.current_answer = ""
        st.session_state.current_question = ""
        st.rerun()

elif st.session_state.document_text and not question:
    st.info("💭 Enter a question above to get started!")
    
elif not st.session_state.document_text:
    st.info("📋 Upload a PDF document first to begin asking questions")

# Sidebar with help and stats
with st.sidebar:
    st.markdown("## 🎯 How to Use")
    st.markdown("""
    1. **Upload** a PDF document
    2. **Ask** any question about the content
    3. **Get** intelligent answers instantly
    """)
    
    st.markdown("## 📊 Question Types")
    st.markdown("""
    - **Definition**: "What is...?"
    - **Summary**: "Summarize..."  
    - **Explanation**: "Explain how..."
    - **List**: "List the main..."
    - **Comparison**: "Compare X and Y"
    - **Factual**: Any specific question
    """)
    
    if st.session_state.document_text:
        st.markdown("## 📈 Document Stats")
        words = len(st.session_state.document_text.split())
        chars = len(st.session_state.document_text)
        st.metric("Words", f"{words:,}")
        st.metric("Characters", f"{chars:,}")
        
        if st.session_state.processed_sentences:
            st.metric("Sentences", len(st.session_state.processed_sentences))
    
    if st.session_state.current_answer:
        st.markdown("## ✅ Current Answer")
        answer_words = len(st.session_state.current_answer.split())
        st.metric("Answer Length", f"{answer_words} words")
        
        # Show answer quality indicator
        if answer_words > 50:
            st.success("🎯 Detailed answer")
        elif answer_words > 20:
            st.info("📝 Good answer")
        else:
            st.warning("⚡ Brief answer")
    
    st.markdown("---")
    st.markdown("## 🔄 Reset")
    if st.button("🗑️ Clear Everything", use_container_width=True):
        # Clear all session state
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

# Footer
st.markdown("---")
st.markdown("💡 **Tips**: Be specific in your questions for better answers. Try different question types!")