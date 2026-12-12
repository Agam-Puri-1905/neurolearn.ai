import os
import json
import requests
import logging
import re

from utils.lesson_checks import GOOD_NARRATION_WORDS, LessonInvalid, clean_chapter, clean_syllabus
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

def get_ai_client():
    openrouter_key = os.getenv("OPENROUTER_API_KEY")
    groq_key = os.getenv("GROQ_API_KEY")
    return openrouter_key, groq_key

def clean_ai_json(raw_text):
    """Deep-clean AI responses for JSON parsing."""
    if not raw_text: 
        return "{}"
    
    # 1. Extract JSON block
    if "```json" in raw_text:
        raw_text = raw_text.split("```json")[-1].split("```")[0]
    elif "```" in raw_text:
        parts = raw_text.split("```")
        raw_text = parts[1] if len(parts) >= 3 else parts[-1]
    
    raw_text = raw_text.strip()
    
    # 2. Remove leading/trailing non-JSON characters
    raw_text = raw_text.lstrip('`\'"')
    raw_text = raw_text.rstrip('`\'"')
    
    # 3. Fix common JSON issues character by character
    result = []
    in_string = False
    prev_char = ''
    
    i = 0
    while i < len(raw_text):
        char = raw_text[i]
        
        # Handle escape sequences
        if char == '\\' and in_string:
            # Valid escape: check next char
            if i + 1 < len(raw_text):
                next_char = raw_text[i + 1]
                if next_char in ['"', '\\', '/', 'b', 'f', 'n', 'r', 't', 'u']:
                    result.append(char)
                    result.append(next_char)
                    i += 2
                    prev_char = next_char
                    continue
                elif next_char in ['\n', '\r']:
                    # Skip escape + newline (malformed)
                    i += 2
                    continue
            result.append(char)
            i += 1
        elif char == '"':
            # Check if it's escaped
            num_backslashes = 0
            for j in range(len(result) - 1, -1, -1):
                if result[j] == '\\':
                    num_backslashes += 1
                else:
                    break
            
            # If even number of backslashes, quote is not escaped
            if num_backslashes % 2 == 0:
                in_string = not in_string
            
            result.append(char)
            i += 1
        elif in_string:
            # Inside string: convert raw newlines
            if char == '\n':
                result.append('\\n')
            elif char == '\r':
                # Skip carriage returns
                if i + 1 < len(raw_text) and raw_text[i + 1] == '\n':
                    result.append('\\n')
                    i += 1
                else:
                    result.append('\\n')
            elif char == '\t':
                result.append('\\t')
            else:
                result.append(char)
            i += 1
            prev_char = char
        else:
            # Outside string
            if char in ['\n', '\r', '\t']:
                # Skip unless it's meaningful spacing
                i += 1
                continue
            result.append(char)
            i += 1
            prev_char = char
    
    cleaned = "".join(result).strip()
    
    # 4. Ensure it's valid JSON start/end
    if not cleaned.startswith('{') and not cleaned.startswith('['):
        cleaned = '{}'
    
    return cleaned

# Current Groq models (checked against Groq's live model list on 2026-12-07; the Llama 3 models were retired).
# Each model has its own free-plan allowance, so lessons, the backup model and photo reading don't use up each other's.
MAIN_MODEL = "openai/gpt-oss-120b"
LIGHT_MODEL = "openai/gpt-oss-20b"


def model_setting(name, default=MAIN_MODEL):
    """A model name from .env, or the current default."""
    return os.getenv(name) or default


def _route(model):
    """Groq unless the name says OpenRouter ("openrouter:<model>" or an "openrouter/..." router name)."""
    if model.startswith("openrouter:"):
        return "openrouter", model[len("openrouter:"):]
    if model.startswith("openrouter/"):
        return "openrouter", model
    return "groq", model


def call_llm(system_prompt, user_prompt, model=None, retries=5, long_reply=False):
    """Ask the AI service. Retries when busy, then tries the backup model once. Logs no lesson content.
    long_reply: room for a long JSON answer (the default limit cut animated lessons off half-way), with
    less hidden "thinking" on gpt-oss models so the whole call stays well inside the free per-minute limit."""
    import time
    openrouter_key, groq_key = get_ai_client()
    model = model or model_setting("SYLLABUS_MODEL")
    service, model_id = _route(model)
    if service == "groq":
        url = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"}
    else:
        url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {openrouter_key}", "HTTP-Referer": "https://neurolearn.ai",
                   "X-Title": "NeuroLearn AI", "Content-Type": "application/json"}

    payload = {"model": model_id, "messages": [{"role": "system", "content": system_prompt},
                                               {"role": "user", "content": user_prompt}]}
    if "json" in system_prompt.lower() or "json" in user_prompt.lower():
        payload["response_format"] = {"type": "json_object"}
    if long_reply:
        payload["max_completion_tokens"] = 6000
        if model_id.startswith("openai/gpt-oss"):
            payload["reasoning_effort"] = "low"

    last_error = None
    for attempt in range(retries):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=60)
            if response.status_code in (429, 500, 502, 503, 529):
                last_error = requests.HTTPError(f"{service} busy ({response.status_code})")
                time.sleep((2 ** attempt) + 1.5)
                continue
            response.raise_for_status()
            content = response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            if not content or not content.strip():
                raise ValueError(f"Empty response from {service}")
            return content
        except requests.HTTPError as e:
            last_error = e
            break   # a wrong request (for example a retired model) won't succeed on retry
        except Exception as e:
            last_error = e
            time.sleep(1)

    logger.warning("AI call failed after retries: %s %s (%s)", service, model_id, type(last_error).__name__)
    fallback = model_setting("FALLBACK_MODEL", LIGHT_MODEL)
    if model != fallback:
        return call_llm(system_prompt, user_prompt, model=fallback, retries=2, long_reply=long_reply)
    raise last_error

def extract_text_from_pdf(pdf_file):
    from PyPDF2 import PdfReader
    try:
        reader = PdfReader(pdf_file)
        text = ""
        for page in reader.pages:
            content = page.extract_text()
            if content:
                text += content + " "
        return text.strip()
    except Exception as e:
        raise ValueError(f"Failed to extract PDF: {str(e)}")

def generate_syllabus(raw_text, preferred_language="en"):
    system_prompt = "You are an expert curriculum designer. Return ONLY raw valid JSON with no markdown, no backticks, no explanation."
    
    lang_instruction = ""
    if preferred_language and preferred_language != "en" and preferred_language in LANGUAGE_NAMES:
        lang_name = LANGUAGE_NAMES[preferred_language]
        lang_instruction = f"\nCRITICAL: You must generate all text fields (topic_title, title, subtitle, content_slice, etc) in {lang_name}. The JSON keys must strictly remain in English!"

    user_prompt = f"""
    Analyze the following content and create a structured learning syllabus.
    CRITICAL: You MUST create between 7-10 Chapters to provide comprehensive coverage of the content.
    {lang_instruction}
    
    For EACH chapter, you MUST extract a targeted content_slice (approx 100-200 words) — this should be 
    a highly concentrated summary or excerpt from the source material covering that chapter's topic. 
    It must capture the most essential facts and concepts for that chapter.
    
    Content: {raw_text[:30000]}
    
    Return this exact JSON format:
    {{
      "topic_title": "string — overall topic name",
      "subject_domain": "string — e.g. Biology, History, Mathematics",
      "total_chapters": 10,
      "overall_difficulty": "beginner|intermediate|advanced",
      "chapters": [
        {{
          "id": 1,
          "title": "string",
          "subtitle": "string",
          "key_concepts": ["concept1", "concept2", "concept3"],
          "estimated_minutes": 5,
          "difficulty": "beginner|intermediate|advanced",
          "content_slice": "string — MUST be a concise summary/excerpt of 100-200 words extracted directly from the source material covering this chapter's key facts."
        }}
      ],
      "prerequisite_warning": "string | null"
    }}
    """
    model = model_setting("SYLLABUS_MODEL")
    return _generate_checked(system_prompt, user_prompt, model, clean_syllabus, "syllabus")


def _generate_checked(system_prompt, user_prompt, model, check, label, attempts=2, long_reply=False):
    """Ask the AI, check the answer, and ask again if it is unusable. Raises LessonInvalid."""
    problem = None
    for attempt in range(attempts):
        raw = call_llm(system_prompt, user_prompt, model=model, long_reply=long_reply)
        try:
            return check(json.loads(clean_ai_json(raw), strict=False))
        except (json.JSONDecodeError, LessonInvalid) as error:
            problem = error
            logger.warning("%s: unusable AI answer, attempt %s", label, attempt + 1)
    raise LessonInvalid(f"{label}: {problem}")


LANGUAGE_NAMES = {"hi": "Hindi", "mr": "Marathi", "ta": "Tamil", "te": "Telugu", "en": "English"}

def process_chapter(chapter, cognitive_style, gender, emotion, learning_profile, raw_text="", assigned_game="true_false_blitz", preferred_language="en"):
    """Generate a fully personalized chapter using ALL profile data."""
    
    # === BUILD COMPREHENSIVE PROFILE MODIFIERS ===
    modifiers = []
    
    # Learning Needs
    if learning_profile.get("has_adhd"):
        modifiers.append("ADHD ADAPTATION: Use very short paragraphs (2-3 sentences max). Include pattern-breaks and surprising facts every 3-4 sentences. Use bullet-style thinking. Add 'checkpoint' summaries frequently. Keep energy varied — alternate between calm explanation and exciting reveals.")
    
    if learning_profile.get("has_dyslexia"):
        modifiers.append("DYSLEXIA ADAPTATION: Use simple, phonetically regular words. Keep sentences under 15 words. Avoid complex multi-syllable jargon. Use lots of concrete examples instead of abstract descriptions. Repeat key terms in slightly different ways to reinforce understanding.")
    
    if learning_profile.get("has_autism"):
        modifiers.append("AUTISM ADAPTATION: Use concrete, literal language — avoid metaphors, idioms, and sarcasm. Provide very clear structure with explicit transitions ('First... Next... Finally...'). Be precise and specific. Avoid ambiguous phrasing. Use factual, predictable language patterns.")
    
    if learning_profile.get("has_anxiety"):
        modifiers.append("ANXIETY ADAPTATION: Use a calming, reassuring tone throughout. Break complex ideas into very small, manageable steps. Include frequent encouragements like 'You're doing well' or 'This is completely normal to find challenging'. Never use alarming or pressuring language. Frame mistakes as positive learning opportunities.")
    
    if learning_profile.get("slow_processing"):
        modifiers.append("SLOW PROCESSING ADAPTATION: Speak at a measured, unhurried pace. Use shorter sentences with clear pauses between ideas. Repeat key points using different words. Give the listener time to absorb each concept before moving on. Summarize before introducing new material.")
    
    if learning_profile.get("working_memory"):
        modifiers.append("WORKING MEMORY ADAPTATION: Use numbered lists and clear sequencing. Repeat key terms frequently. Provide mini-summaries after every 2-3 new concepts. Use mnemonics and memory hooks. Keep the thread of the topic very explicit — always connect back to the main idea.")
    
    if learning_profile.get("sensory_sensitive"):
        modifiers.append("SENSORY SENSITIVITY ADAPTATION: Use a calm, even, predictable tone throughout. Avoid sudden shifts in energy or style. No exclamation marks or aggressive language. Keep descriptions gentle and measured. Avoid overwhelming lists of details.")
    
    # Confidence Level
    confidence = learning_profile.get("confidence_level", "medium")
    if confidence == "low":
        modifiers.append("LOW CONFIDENCE: Be extra encouraging and supportive. Celebrate small wins. Use phrases like 'You might already know this...' and 'Great job getting this far!'. Start with the easiest concepts first and build up gradually. Never assume prior knowledge.")
    elif confidence == "high":
        modifiers.append("HIGH CONFIDENCE: Challenge the learner with deeper insights and 'did you know?' facts. Use a slightly more advanced vocabulary. Include extension questions that provoke critical thinking. Be enthusiastic but don't over-explain basics.")
    
    # ADHD SUBTYPE-SPECIFIC MODIFIERS
    adhd_subtype = learning_profile.get("adhd_subtype", "typical")
    if adhd_subtype == "adhd_hyperfocus":
        interests = ", ".join(learning_profile.get("special_interests", [])[:3]) or "technology"
        modifiers.append(f"ADHD HYPERFOCUS: The student hyperfocuses on specific interests ({interests}). Where possible, draw analogies and examples from these interest areas. Build bridges: 'This is like how [interest] works...' Use these topics as entry points into abstract concepts.")

    if adhd_subtype == "adhd_severe":
        modifiers.append("ADHD SEVERE: Use maximum pattern-breaking. Every paragraph must start with a different structural form — question, fact-bomb, story hook, challenge. Include '⚡ QUICK CHECK' callouts every 2-3 paragraphs. Keep each idea to 1-2 sentences. Use dashes and line breaks aggressively.")

    session_length = learning_profile.get("session_length_pref", 10)
    if session_length <= 5:
        modifiers.append(f"MICRO-SESSION MODE: This learner prefers sessions of {session_length} minutes maximum. Make the narration ultra-dense but short. Use bullet-style thinking. Prioritise the 3 most critical concepts only.")

    # DYSLEXIA SUBTYPES
    if learning_profile.get("dyslexia_tracking"):
        modifiers.append("DYSLEXIA TRACKING: The student loses their place while reading. Use very short paragraphs (2-3 sentences max). Add blank lines between every paragraph. Start each new idea on a new line. Avoid long sentences that wrap. Never use more than 60 characters per sentence.")

    if learning_profile.get("irlen_syndrome"):
        modifiers.append("IRLEN SYNDROME: Student is sensitive to high-contrast black-on-white text. The UI will apply a tinted overlay. Narration should be structured to work with audio-first delivery — the visual display is secondary.")

    # DYSGRAPHIA
    if learning_profile.get("has_dysgraphia"):
        modifiers.append("DYSGRAPHIA: This student struggles with writing. ALL quiz questions must be multiple-choice — never open text. Game items must use drag/drop or true-false — never typed input. Use voice-first framing: 'You can say your answer aloud.'")

    if learning_profile.get("dysgraphia_organisation"):
        modifiers.append("DYSGRAPHIA ORGANISATION: Student struggles to organise written thoughts. The narration should model organised thinking explicitly: use numbered lists, clear transitions ('First... The reason for this is... This means that...'), and show how ideas connect.")

    # DYSCALCULIA
    if learning_profile.get("has_dyscalculia"):
        modifiers.append("DYSCALCULIA: Student has difficulty with numbers and sequences. Replace all numerical examples with concrete visual analogies (e.g. 'imagine 10 apples' not 'a quantity of 10'). Show sequences as 'first this happens, then this happens' with explicit ordering language. Never use percentages without a visual metaphor.")

    # AUTISM SUBTYPES
    if learning_profile.get("autism_routine"):
        modifiers.append("AUTISM ROUTINE: Begin every lecture with an explicit 'Today's plan' section listing exactly what will be covered, in order. Use this exact format: 'In this chapter, we will: (1) ... (2) ... (3) ...' Never introduce unexpected topics. Summarise at the end: 'We have now covered: (1) ... (2) ... (3)...'")

    if learning_profile.get("autism_special_interest") and learning_profile.get("special_interests"):
        interests = ", ".join(learning_profile.get("special_interests", [])[:2])
        modifiers.append(f"AUTISM SPECIAL INTEREST: Whenever introducing abstract concepts, connect them to {interests} first. This is highly motivating for this student. Lead with the familiar before the new.")

    if learning_profile.get("autism_literal"):
        modifiers.append("AUTISM LITERAL LANGUAGE: Use ONLY concrete, literal language. Avoid all idioms ('piece of cake', 'on the fence'), metaphors, sarcasm, and implied meanings. If an analogy must be used, explicitly flag it: 'This is a comparison, not literally true: [analogy].' Be precise with numbers, avoid approximations unless labeled as such.")

    # ANXIETY SUBTYPES
    if learning_profile.get("anxiety_overwhelm"):
        modifiers.append("ANXIETY OVERWHELM: Present information in the smallest possible chunks. Never introduce more than ONE new concept per paragraph. After each new concept, pause with a summary: 'So far, all you need to remember is: [one thing].' Before moving to the next concept, explicitly say 'You've got that. Now here's the next piece.'")

    if learning_profile.get("anxiety_tests"):
        modifiers.append("ANXIETY TESTS: Frame all quiz and game elements as 'practice' or 'exploration', never as 'test' or 'score'. Use language like 'Let's try this out' and 'There's no wrong answer here, just checking in.' Quiz questions should use past-tense framing: 'We just talked about...' to anchor the question in safe, known territory.")

    if learning_profile.get("anxiety_reassurance"):
        modifiers.append("ANXIETY REASSURANCE: Include explicit reassurance phrases every 3-4 paragraphs: phrases like 'You are doing brilliantly', 'This is completely normal to find tricky', 'Many people find this part interesting once it clicks.' Never use phrases that imply the student should already know something.")

    # SENSORY SUBTYPES
    if learning_profile.get("sensory_auditory"):
        modifiers.append("SENSORY AUDITORY: Adjust TTS to tts_rate: '-15%' and tts_pitch: '-3Hz' for a lower, calmer audio experience. Avoid exclamatory language that would cause the TTS to raise its inflection. No sound effects or musical stingers should play around this learner's content.")

    if learning_profile.get("sensory_visual"):
        modifiers.append("SENSORY VISUAL: The UI will apply a reduced-stimulation mode — no animations, muted palette. The narration visualization (mermaid diagram) should use minimal branching — no more than 3 levels deep, no more than 4 nodes per level. Simple mindmaps only.")

    # WORKING MEMORY SEVERITY
    wm_severity = learning_profile.get("working_memory_severity", "typical")
    if wm_severity == "significant":
        modifiers.append("WORKING MEMORY SEVERE: Use only 2-step instructions at most. Repeat the chapter's key term in every paragraph — do not assume the reader holds it in mind. After every 2 new pieces of information, add a consolidation line: 'Remember: [concept 1] and [concept 2] — that is all.' Use bold text markers for the single most important term per paragraph.")

    # PARENT NOTES
    parent_notes = learning_profile.get("parent_notes", "").strip()
    if parent_notes:
        modifiers.append(f"PARENT NOTES (from guardian): '{parent_notes}' — incorporate these observations to inform tone and approach where relevant.")

    # Age Range
    age_range = learning_profile.get("age_range", "")
    if age_range:
        if age_range in ["5-7", "6-8"]:
            modifiers.append(f"AGE {age_range}: Use very simple vocabulary suitable for early elementary. Use playful, story-like language. Relate everything to daily activities a young child would understand (school, home, playing, eating).")
        elif age_range in ["8-10", "9-11"]:
            modifiers.append(f"AGE {age_range}: Use clear, age-appropriate vocabulary for upper elementary. Include relatable examples from school life, hobbies, and popular culture appropriate for this age. Can introduce some subject-specific terms with explanation.")
        elif age_range in ["11-13", "12-14"]:
            modifiers.append(f"AGE {age_range}: Use middle-school level vocabulary. Can handle more abstract concepts with concrete examples. Include interesting facts and connections to real-world applications to maintain engagement.")
        elif age_range in ["14-16", "15-17", "16-18"]:
            modifiers.append(f"AGE {age_range}: Use secondary-school level vocabulary. Can handle complex ideas, abstract reasoning, and subject-specific terminology. Be direct and intellectually engaging.")
    
    # Emotional State
    if emotion == "great":
        modifiers.append("MOOD — GREAT: The learner is feeling fantastic! Match their energy with an enthusiastic, upbeat tone. Use exciting language, celebrate the joy of learning, and maintain high engagement. Include fun challenges.")
    elif emotion == "okay":
        modifiers.append("MOOD — OKAY: The learner is in a neutral mood. Use a balanced, steady, warm tone. Be engaging but not overwhelming. Maintain a comfortable pace.")
    elif emotion == "tired":
        modifiers.append("MOOD — TIRED: The learner is tired. Be gentle, supportive, and use a lower-energy but warm tone. Keep sections shorter. Include encouraging pauses like 'Take your time with this one.' Don't demand too much cognitive effort at once.")
    elif emotion == "anxious":
        modifiers.append("MOOD — ANXIOUS: The learner is feeling anxious. Be extra calming and reassuring. Start with something easy and familiar. Use phrases like 'Don't worry, we'll go through this step by step.' Avoid time pressure language. Create a safe learning space through words.")
    
    # Cognitive Style
    if cognitive_style == "focus":
        modifiers.append("STYLE — FOCUS MODE: Use structured, calm, deep-dive prose. Rich explanations with layered detail. Measured pacing. Think 'documentary narrator' style — thoughtful, wise, and clear.")
    elif cognitive_style == "energy":
        modifiers.append("STYLE — ENERGY MODE: Use punchy, fast-paced, energetic language! Short impactful sentences. Think 'hype coach' — exciting, dynamic, with rhythm and drive. Use rhetorical questions to maintain engagement.")
    
    active_modifiers_text = "\n".join(modifiers) if modifiers else "No special adaptations needed. Use a friendly, clear teaching style."

    # === MULTILINGUAL SUPPORT ===
    if preferred_language and preferred_language != "en" and preferred_language in LANGUAGE_NAMES:
        lang_name = LANGUAGE_NAMES[preferred_language]
        active_modifiers_text += f"\nLANGUAGE: Generate the entire narration_script in {lang_name}. All game item statements, quiz questions, options, and explanations must also be in {lang_name}. Only the JSON keys stay in English."
    
    # === VOICE SELECTION ===
    if gender == "male":
        voice_options = "en-GB-RyanNeural or en-US-GuyNeural"
    else:
        voice_options = "en-GB-SoniaNeural or en-AU-NatashaNeural"
    
    # === DETERMINE TTS PARAMETERS FROM PROFILE ===
    tts_guidance = ""
    if learning_profile.get("slow_processing") or emotion == "tired":
        tts_guidance = 'Use tts_rate: "-10%" for slower pace.'
    elif cognitive_style == "energy" and emotion == "great":
        tts_guidance = 'Use tts_rate: "+10%" for energetic pace.'
    else:
        tts_guidance = 'Use tts_rate: "+0%" for balanced pace.'
    
    # === BUILD AI PROMPT ===
    # Use the comprehensive content_slice from syllabus, which is now 500+ words
    content_context = chapter.get('content_slice', chapter.get('subtitle', chapter['title']))
    
    system_prompt = """You are an expert educational AI that creates deeply personalized, comprehensive learning content. 
You MUST create thorough, detailed lectures that fully cover the promised chapter topic—not just brief introductions.
Return ONLY raw valid JSON. No markdown, no backticks, no explanation."""

    if assigned_game == "true_false_blitz":
        game_items_prompt = '''"game_items": [
    {"statement": "string — statement MUST be derived strictly from the generated lecture", "answer": true, "explanation": "string"},
    {"statement": "string — statement MUST be derived strictly from the generated lecture", "answer": false, "explanation": "string"}
  ]'''
    elif assigned_game == "concept_connect":
        game_items_prompt = '''"game_items": [
    {"id": "c1", "left": "Concept Term (from lecture)", "right": "Matching Definition or Example (from lecture)"}
  ]'''
    elif assigned_game == "sequence_sort":
        game_items_prompt = '''"game_items": [
    {"id": "step1", "text": "First Step (based on lecture process)", "correct_position": 1},
    {"id": "step2", "text": "Second Step", "correct_position": 2}
  ]'''
    elif assigned_game == "label_match":
        game_items_prompt = '''"game_items": [
    {"id": "zone1", "label": "Group A (from lecture)", "correct_zone": "zone1", "hint_color": "#06b6d4"}
  ]'''
    elif assigned_game == "code_drop":
        game_items_prompt = '''"game_items": [
    {"question": "string — problem based on lecture", "expected_code": "string", "choices": ["choice 1", "choice 2", "choice 3"]}
  ]'''
    else:
        game_items_prompt = '''"game_items": []'''

    user_prompt = f"""Generate a COMPREHENSIVE, in-depth learning module for:
Chapter: "{chapter['title']}"
Key Concepts: {", ".join(chapter.get('key_concepts', [])[:5])}
Difficulty: {chapter.get('difficulty', 'intermediate')}

SOURCE MATERIAL (Use this to build a DETAILED, THOROUGH lecture):
{raw_text[:30000] if raw_text else content_context[:5000]}

=== LEARNER PROFILE (YOU MUST FOLLOW THESE ADAPTATIONS) ===
{active_modifiers_text}

=== VOICE GUIDANCE ===
Select narrator_voice from: {voice_options}
{tts_guidance}

=== VISUALIZATION ===
Create a valid mermaid.js mindmap for this chapter.
CRITICAL MERMAID SYNTAX RULES:
1. The very first line MUST be exactly `mindmap` (no brackets, no parentheses).
2. The second line must be indented and use double parentheses for the root node, exactly like: `  root((Topic Name))`
3. Use strict 2-space nesting. Do not use colons or assignments.
Example format:
mindmap
  root((Machine Learning))
    Supervised
      Labeled Data
    Unsupervised
      Clustering

Return this exact JSON structure:
{{
  "chapter_id": {chapter['id']},
  "narration_script": "string — ⚠️ MANDATORY REQUIREMENT: Generate a COMPREHENSIVE, DETAILED lecture of MINIMUM 1500-2000 words. You MUST strictly adopt the vocabulary, tone, and complexity dictated by the AGE and cognitive modifiers in the LEARNER PROFILE. Provide 2-3 relatable real-world examples that match their age. Write in a conversational tone. Every statement should have supporting detail.",
  "narrator_voice": "exact voice ID from options above",
  "tts_rate": "rate string like -10% or +5% or +0%",
  "tts_pitch": "pitch string like -2Hz or +3Hz or +0Hz",
  "visualization": {{
    "type": "mindmap",
    "title": "string — descriptive title for the diagram",
    "mermaid_code": "string — valid mermaid mindmap code"
  }},
  "game_type": "{assigned_game}",
  "game_title": "string — engaging game title",
  "game_instruction": "string — clear instructions",
  "game_difficulty": "easy|medium|hard",
  "game_note": "CRITICAL: The game_items MUST explicitly test the unique content presented in the narration_script. The language and concepts MUST perfectly match the learner's AGE group.",
  {game_items_prompt},
  "quiz_questions_note": "CRITICAL: All quiz questions & explanations MUST use vocabulary strictly appropriate for the learner's AGE.",
  "quiz_questions": [
    {{
      "question": "string — MUST test specific knowledge taught in the narration_script",
      "options": ["A", "B", "C", "D"],
      "correct": 0,
      "explanation": "string — reference the lecture"
    }},
    {{
      "question": "string — MUST test specific knowledge taught in the narration_script",
      "options": ["A", "B", "C", "D"],
      "correct": 1,
      "explanation": "string — reference the lecture"
    }},
    {{
      "question": "string — MUST test specific knowledge taught in the narration_script",
      "options": ["A", "B", "C", "D"],
      "correct": 2,
      "explanation": "string — reference the lecture"
    }},
    {{
      "question": "string — MUST test specific knowledge taught in the narration_script",
      "options": ["A", "B", "C", "D"],
      "correct": 3,
      "explanation": "string — reference the lecture"
    }}
  ],
  "xp_reward": 250,
  "badge_name": "string — creative badge name",
  "badge_emoji": "string — single emoji",
  "improvement_tip": "string — personalized tip based on learner profile",
  "key_concepts": ["concept1", "concept2", "concept3"]
}}"""

    model = model_setting("CHAPTER_MODEL")

    def check(d):
        return clean_chapter(d, assigned_game)

    data = _generate_checked(system_prompt, user_prompt, model, check, "chapter", attempts=3)
    if len(data["narration_script"].split()) < GOOD_NARRATION_WORDS:
        # Usable but thin: ask once more for a fuller lesson and keep whichever is longer.
        try:
            longer = _generate_checked(system_prompt, user_prompt, model, check, "chapter", attempts=1)
            if len(longer["narration_script"].split()) > len(data["narration_script"].split()):
                data = longer
        except (LessonInvalid, requests.exceptions.RequestException):
            pass

    voice = re.search(r"[a-z]{2}-[A-Z]{2}-\w+Neural", str(data.get("narrator_voice", "")))
    data["narrator_voice"] = voice.group(0) if voice else "en-US-AriaNeural"
    rate = re.search(r"[-+]?\d+%", str(data.get("tts_rate", "")))
    data["tts_rate"] = rate.group(0) if rate else "+0%"
    pitch = re.search(r"[-+]?\d+Hz", str(data.get("tts_pitch", "")))
    data["tts_pitch"] = pitch.group(0) if pitch else "+0Hz"

    viz = data.get("visualization") if isinstance(data.get("visualization"), dict) else {}
    code = viz.get("mermaid_code")
    if not isinstance(code, str) or not code.strip().startswith("mindmap"):
        def node(text):
            return " ".join(text.replace("(", " ").replace(")", " ").split())
        concepts = "".join(f"\n    {node(c)}" for c in data["key_concepts"][:6])
        code = f"mindmap\n  root(({node(chapter.get('title', 'Topic'))})){concepts}"
    data["visualization"] = {"type": "mindmap", "title": viz.get("title") or chapter.get("title", ""),
                             "mermaid_code": code}
    return data
