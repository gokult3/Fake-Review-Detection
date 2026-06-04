import streamlit as st
import joblib
import numpy as np
from sentence_transformers import SentenceTransformer
import pandas as pd
import re
import os
import sys
import json
import logging
from pathlib import Path
import io
from PIL import Image

# Configure logging for AWS EC2 debugging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Get the application directory
APP_DIR = Path(__file__).parent.absolute()
logger.info(f"Application directory: {APP_DIR}")

# Optional YOLO features
try:
    from ultralytics import YOLO
    import cv2
    YOLO_AVAILABLE = True
    logger.info("YOLO available")
except ImportError as e:
    YOLO_AVAILABLE = False
    logger.warning(f"YOLO not available: {e}")

st.set_page_config(
    page_title="Fake Review Detector",
    page_icon="🔍",
    layout="wide"
)

st.markdown("""
<style>
.block-container { padding-top: 1.5rem !important; max-width: 1100px !important; }

.frd-title { font-size: 30px; font-weight: 800; color: inherit; margin: 0; }
.frd-sub   { font-size: 14px; opacity: 0.55; margin-top: 4px; }

.big-pct   { font-size: 40px; font-weight: 800; text-align: center; margin: 0; line-height: 1; }
.big-label { font-size: 12px; text-align: center; opacity: 0.55; margin-top: 5px; }
.pct-fake    { color: #ff5252; }
.pct-genuine { color: #00e676; }
.pct-conf    { color: #448aff; }

.verdict-fake {
    background: rgba(229,57,53,0.12);
    border-left: 5px solid #e53935;
    border-radius: 0 12px 12px 0;
    padding: 1rem 1.25rem; margin-top: 0.75rem;
}
.verdict-genuine {
    background: rgba(0,200,83,0.10);
    border-left: 5px solid #00c853;
    border-radius: 0 12px 12px 0;
    padding: 1rem 1.25rem; margin-top: 0.75rem;
}
.verdict-fake strong    { color: #ff5252; font-size: 17px; }
.verdict-genuine strong { color: #00e676; font-size: 17px; }
.verdict-fake p, .verdict-genuine p { margin: 6px 0 0; font-size: 13px; opacity: 0.8; }

.spam-box {
    background: rgba(255,152,0,0.10);
    border-left: 4px solid #ff9800;
    border-radius: 0 10px 10px 0;
    padding: .85rem 1.1rem; margin-top: .5rem;
}
.spam-word {
    display: inline-block;
    background: rgba(255,82,82,0.2);
    color: #ff5252;
    border-radius: 6px;
    padding: 2px 8px;
    margin: 2px 3px;
    font-size: 13px;
    font-weight: 600;
    border: 1px solid rgba(255,82,82,0.3);
}
.reason-item {
    background: rgba(255,255,255,0.05);
    border-radius: 8px;
    padding: 8px 12px;
    margin: 5px 0;
    font-size: 13px;
    border-left: 3px solid;
}
.reason-bad  { border-color: #ff5252; }
.reason-good { border-color: #00c853; }
.reason-warn { border-color: #ff9800; }

.sample-card {
    background: rgba(255,255,255,0.04);
    border: 0.5px solid rgba(255,255,255,0.1);
    border-radius: 10px;
    padding: .85rem 1rem;
    margin-bottom: 8px;
    cursor: pointer;
}
.sample-card:hover { background: rgba(255,255,255,0.08); }

.review-echo {
    background: rgba(100,149,237,0.08);
    border-radius: 10px;
    padding: .75rem 1rem;
    font-size: 13px;
    border-left: 3px solid cornflowerblue;
    margin-top: .5rem;
    opacity: 0.85;
}
.meter-wrap {
    background: rgba(255,255,255,0.08);
    border-radius: 8px;
    height: 14px;
    overflow: hidden;
    margin-top: 4px;
}
.meter-fill {
    height: 100%;
    border-radius: 8px;
    transition: width .6s ease;
}
</style>
""", unsafe_allow_html=True)

# ── Spam signal words ───────────────────────────────────────────
SPAM_WORDS = [
    "must buy","must-buy","best ever","changed my life","life changing",
    "absolutely amazing","totally perfect","100% recommend","highly recommend",
    "best product","incredible","fantastic","amazing","awesome","love it",
    "5 stars","five stars","exceeded expectations","world class","unbelievable",
    "don't hesitate","buy now","order now","hurry","limited time","best deal",
    "no complaints","perfect product","exactly as described","fast delivery",
    "great quality","top quality","superb","outstanding","excellent","wonderful",
    "mind blowing","mind-blowing","blown away","beyond expectations"
]

GENUINE_SIGNALS = [
    "however","but","although","issue","problem","returned","disappointed",
    "average","okay","decent","not bad","could be better","mixed feelings",
    "expected more","slight issue","minor problem","would have liked",
    "not perfect","takes time","learning curve","improvement needed"
]

SAMPLE_REVIEWS = [
    {"text": "This product is absolutely amazing! Best purchase I have ever made in my life. Must buy for everyone! 100% recommend, totally perfect and incredible quality!", "label": "Likely Fake"},
    {"text": "The laptop works well for basic tasks. Battery life is decent around 6 hours. However the keyboard feels a bit stiff and took some getting used to. Overall okay for the price.", "label": "Likely Genuine"},
    {"text": "Wow! Life changing product! Exceeded all my expectations! World class quality! Don't hesitate, buy now! Five stars! Unbelievable value!", "label": "Likely Fake"},
    {"text": "I bought this for my home office. Setup was straightforward. There is a slight issue with the cable being short but manageable. Sound quality is good, not perfect but decent for the price.", "label": "Likely Genuine"},
    {"text": "Outstanding product! Mind blowing results! Blown away by the quality! Best deal ever! Order now before it runs out!", "label": "Likely Fake"},
]

# ── Helpers ─────────────────────────────────────────────────────
def detect_spam_words(text):
    found = []
    lower = text.lower()
    for w in SPAM_WORDS:
        if w in lower:
            found.append(w)
    return list(set(found))

def detect_genuine_signals(text):
    found = []
    lower = text.lower()
    for w in GENUINE_SIGNALS:
        if w in lower:
            found.append(w)
    return list(set(found))

def build_reasons(text, fake_pct, spam_words, genuine_signals, rating, word_count):
    reasons = []
    if spam_words:
        reasons.append(("bad", f"Contains {len(spam_words)} spam/hype word(s): {', '.join(spam_words[:4])}"))
    if fake_pct > 70:
        reasons.append(("bad", "Very high fake probability from NLP model"))
    elif fake_pct > 50:
        reasons.append(("warn", "Moderate fake signals detected by model"))
    if word_count < 20:
        reasons.append(("bad", f"Very short review ({word_count} words) — often fake"))
    elif word_count > 80:
        reasons.append(("good", f"Detailed review ({word_count} words) — genuine signal"))
    exclaim = text.count("!")
    if exclaim >= 3:
        reasons.append(("bad", f"Excessive exclamation marks ({exclaim}!) — spam pattern"))
    if genuine_signals:
        reasons.append(("good", f"Contains balanced language: {', '.join(genuine_signals[:3])}"))
    if rating == 5 and fake_pct > 60:
        reasons.append(("warn", "5-star rating combined with hype language — suspicious"))
    elif rating in [3, 4] and fake_pct < 50:
        reasons.append(("good", "Mid-range rating suggests honest opinion"))
    upper_ratio = sum(1 for c in text if c.isupper()) / max(len(text), 1)
    if upper_ratio > 0.15:
        reasons.append(("bad", "High ratio of CAPITAL LETTERS — aggressive/fake tone"))
    return reasons

def star_display(rating):
    return "⭐" * rating + "☆" * (5 - rating)

def process_image_with_yolo(image_file):
    """Process image with YOLO and return detections"""
    if not YOLO_AVAILABLE or not yolo_model:
        return None, "YOLO model not available"
    try:
        image = Image.open(image_file)
        image_array = np.array(image)
        results = yolo_model(image_array)
        detections = []
        for r in results:
            for box in r.boxes:
                detections.append({
                    "class": r.names[int(box.cls[0])],
                    "confidence": float(box.conf[0]) * 100,
                    "x1": float(box.xyxy[0][0]),
                    "y1": float(box.xyxy[0][1]),
                    "x2": float(box.xyxy[0][2]),
                    "y2": float(box.xyxy[0][3])
                })
        return detections, image
    except Exception as e:
        return None, f"Error processing image: {str(e)}"

def get_moderation_score(detections):
    """Calculate moderation score based on detections"""
    if not detections:
        return {"score": 0, "level": "🟢 SAFE", "reason": "No objects detected"}
    
    # Define suspicious objects
    suspicious_objects = ["weapon", "gun", "knife", "violence", "adult", "explicit"]
    adult_objects = ["adult", "explicit", "nude", "NSFW"]
    
    high_risk = sum(1 for d in detections if any(sus in d["class"].lower() for sus in suspicious_objects))
    adult_count = sum(1 for d in detections if any(a in d["class"].lower() for a in adult_objects))
    total = len(detections)
    
    if adult_count > 0:
        score = 90
        level = "🔴 EXPLICIT"
        reason = f"Detected {adult_count} explicit content"
    elif high_risk > 0:
        score = 75
        level = "🟠 HIGH RISK"
        reason = f"Detected {high_risk} suspicious objects"
    elif total > 10:
        score = 45
        level = "🟡 MODERATE"
        reason = f"Detected {total} objects - review content"
    else:
        score = 20
        level = "🟢 SAFE"
        reason = f"Detected {total} standard objects only"
    
    return {"score": score, "level": level, "reason": reason, "count": total}

@st.cache_resource
def load_resources():
    try:
        # Use absolute paths for reliability in Docker/AWS
        model_path = APP_DIR / "fake_review_model.pkl"
        logger.info(f"Looking for model at: {model_path}")
        
        if not model_path.exists():
            error_msg = f"❌ Model file not found: {model_path}"
            logger.error(error_msg)
            st.error(error_msg)
            st.stop()
        
        logger.info(f"Loading model from {model_path}")
        model = joblib.load(str(model_path))
        logger.info("Model loaded successfully")
        
        logger.info("Loading SentenceTransformer embedder")
        embedder = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Embedder loaded successfully")
        
        return model, embedder
    except FileNotFoundError as e:
        error_msg = f"❌ Error: Could not find model file. {str(e)}"
        logger.error(error_msg)
        st.error(error_msg)
        st.stop()
    except Exception as e:
        error_msg = f"❌ Error loading resources: {str(e)}"
        logger.error(error_msg, exc_info=True)
        st.error(error_msg)
        st.stop()

@st.cache_resource
def load_yolo_model():
    """Load YOLO model for optional image detection"""
    if not YOLO_AVAILABLE:
        return None
    try:
        yolo_path = APP_DIR / "yolov8n.pt"
        if yolo_path.exists():
            logger.info(f"Loading YOLO model from {yolo_path}")
            return YOLO(str(yolo_path))
        else:
            logger.warning(f"YOLO model not found at {yolo_path}")
            return None
    except Exception as e:
        logger.error(f"Error loading YOLO model: {str(e)}", exc_info=True)
        return None

@st.cache_data
def load_text_embeddings():
    """Load pre-computed text embeddings if available"""
    try:
        embeddings_path = APP_DIR / "text_embeddings.npy"
        if embeddings_path.exists():
            logger.info(f"Loading text embeddings from {embeddings_path}")
            return np.load(str(embeddings_path))
        else:
            logger.warning(f"Text embeddings not found at {embeddings_path}")
            return None
    except Exception as e:
        logger.error(f"Error loading text embeddings: {str(e)}", exc_info=True)
        return None

try:
    logger.info("Initializing application resources")
    model, embedder = load_resources()
    yolo_model = load_yolo_model()
    text_embeddings = load_text_embeddings()
    logger.info("All resources initialized successfully")
except Exception as e:
    error_msg = f"❌ Failed to initialize application: {str(e)}"
    logger.error(error_msg, exc_info=True)
    st.error(error_msg)
    st.stop()

# Initialize session state
if "detections" not in st.session_state:
    st.session_state.detections = None
if "media_result" not in st.session_state:
    st.session_state.media_result = None
if "analyze_button" not in st.session_state:
    st.session_state.analyze_button = False
if "review_text" not in st.session_state:
    st.session_state.review_text = ""
if "review_rating" not in st.session_state:
    st.session_state.review_rating = 5

# ── Layout ──────────────────────────────────────────────────────
st.markdown("""
<div style="padding:.5rem 0 1rem">
    <div class="frd-title">🔍 Fake Review Detector</div>
    <div class="frd-sub">AI-powered multimodal fake review analysis · NLP + Spam signals + Rating analysis</div>
</div>
""", unsafe_allow_html=True)

left_col, right_col = st.columns([3, 2], gap="large")

# ══════════════════════════════════════════════════════════════
# LEFT COLUMN — Input & Results
# ══════════════════════════════════════════════════════════════
with left_col:

    # ── Tabs for different input types ───────────────────────
    input_tab1, input_tab2 = st.tabs(["📸 Image/Video", "✍️ Text Review"])
    
    with input_tab1:
        st.markdown("#### 📸 Upload Media & Detect")
        uploaded_file = st.file_uploader(
            "Choose an image or video",
            type=["jpg", "jpeg", "png", "gif", "mp4", "avi", "mov"],
            label_visibility="collapsed"
        )
        
        if uploaded_file:
            col1, col2 = st.columns(2)
            with col1:
                detect_btn = st.button("🔍 Detect Objects", use_container_width=True, type="primary")
            with col2:
                clear_media = st.button("🗑️ Clear Media", use_container_width=True)
            
            if clear_media:
                st.rerun()
            
            # Show uploaded file
            if uploaded_file.type.startswith("image"):
                st.image(uploaded_file, caption="Uploaded Image", use_column_width=True)
            else:
                st.info(f"📹 Video file: {uploaded_file.name}")
            
            if detect_btn:
                with st.spinner("Running object detection..."):
                    detections, result = process_image_with_yolo(uploaded_file)
                    
                    if isinstance(result, str) and "Error" in result:
                        st.error(f"❌ {result}")
                    else:
                        st.session_state.detections = detections
                        st.session_state.media_result = result
                        st.success(f"✅ Detected {len(detections) if detections else 0} objects")
        else:
            st.info("📂 Upload an image or video to start detection")
    
    with input_tab2:
        st.markdown("#### ✍️ Text Review Analysis")

        rating = st.select_slider(
            "⭐ Product rating given by reviewer",
            options=[1, 2, 3, 4, 5],
            value=5,
            format_func=lambda x: f"{star_display(x)}  ({x}/5)"
        )

        review = st.text_area(
            "Review text",
            height=150,
            placeholder="Paste or type a product review here…",
            label_visibility="collapsed"
        )

        c1, c2 = st.columns(2)
        with c1:
            if st.button("🚀 Analyze Review", type="primary", use_container_width=True):
                st.session_state.analyze_button = True
                st.session_state.review_text = review
                st.session_state.review_rating = rating
        with c2:
            if st.button("🗑️ Clear", use_container_width=True):
                st.session_state.analyze_button = False
                st.session_state.review_text = ""
                st.session_state.review_rating = 5
                st.rerun()
    
    # ── Show analysis results below tabs ───────────────────────
    if st.session_state.get("analyze_button") and st.session_state.get("review_text", "").strip():
        review = st.session_state.get("review_text", "")
        rating = st.session_state.get("review_rating", 5)
        
        with st.spinner("Running AI analysis…"):
            embedding    = embedder.encode([review])
            prediction   = model.predict(embedding)[0]
            probs        = model.predict_proba(embedding)[0]
            genuine_pct  = round(float(probs[0]) * 100, 1)
            fake_pct     = round(float(probs[1]) * 100, 1)
            confidence   = max(genuine_pct, fake_pct)
            is_fake      = int(prediction) == 1
            spam_words   = detect_spam_words(review)
            gen_signals  = detect_genuine_signals(review)
            word_count   = len(review.split())
            reasons      = build_reasons(review, fake_pct, spam_words, gen_signals, rating, word_count)

        # boost fake score if many spam words
        spam_boost = min(len(spam_words) * 3.5, 20)
        display_fake = min(round(fake_pct + spam_boost, 1), 99.0) if is_fake else fake_pct
        display_gen  = round(100 - display_fake, 1)

        st.divider()

        # ── Big 3 metrics ───────────────────────────────
        m1, m2, m3 = st.columns(3)
        with m1:
            st.markdown(f'<p class="big-pct pct-genuine">{display_gen}%</p><p class="big-label">✅ Genuine</p>', unsafe_allow_html=True)
        with m2:
            st.markdown(f'<p class="big-pct pct-fake">{display_fake}%</p><p class="big-label">🚨 Fake</p>', unsafe_allow_html=True)
        with m3:
            st.markdown(f'<p class="big-pct pct-conf">{confidence}%</p><p class="big-label">🎯 Confidence</p>', unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # ── Visual meter bars ───────────────────────────
        st.markdown(f"""
        <div style="font-size:13px;opacity:.7;margin-bottom:4px">Genuine probability</div>
        <div class="meter-wrap">
            <div class="meter-fill" style="width:{display_gen}%;background:#00c853"></div>
        </div>
        <div style="font-size:13px;opacity:.7;margin:8px 0 4px">Fake probability</div>
        <div class="meter-wrap">
            <div class="meter-fill" style="width:{display_fake}%;background:#ff5252"></div>
        </div>
        <div style="font-size:13px;opacity:.7;margin:8px 0 4px">Model confidence</div>
        <div class="meter-wrap">
            <div class="meter-fill" style="width:{confidence}%;background:#448aff"></div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # ── Spam word highlight ─────────────────────────
        if spam_words:
            spam_pills = " ".join([f'<span class="spam-word">{w}</span>' for w in spam_words])
            st.markdown(f"""
            <div class="spam-box">
                <strong style="color:#ff9800">⚠️ {len(spam_words)} spam/hype signal(s) detected</strong><br>
                <div style="margin-top:8px">{spam_pills}</div>
                <div style="font-size:12px;opacity:.6;margin-top:8px">
                    These words are commonly found in fake or paid reviews.
                    Each adds to the fake probability score.
                </div>
            </div>
            """, unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

        # ── Verdict ─────────────────────────────────────
        if is_fake or display_fake > 55:
            st.markdown(f"""
            <div class="verdict-fake">
                <strong>🚨 FAKE REVIEW — {display_fake}% probability this is FAKE</strong>
                <p>The AI model detected strong fake/spam patterns in this review.
                It is <b>{display_fake}%</b> likely this is NOT a genuine customer review.
                Found <b>{len(spam_words)}</b> hype word(s) and
                <b>{review.count('!')}</b> exclamation mark(s).
                Rating given: {star_display(rating)}</p>
            </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown(f"""
            <div class="verdict-genuine">
                <strong>✅ GENUINE REVIEW — {display_gen}% probability this is REAL</strong>
                <p>This review appears to be written by a real customer.
                The model found balanced language and genuine patterns.
                Confidence: <b>{confidence}%</b>.
                Rating given: {star_display(rating)}</p>
            </div>
            """, unsafe_allow_html=True)

        # ── Review echo ─────────────────────────────────
        st.markdown(f"""
        <div class="review-echo">
            <small style="opacity:.5">Review analyzed ({word_count} words, rating {rating}/5):</small><br>
            "{review[:200]}{"…" if len(review)>200 else ""}"
        </div>
        """, unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════
# RIGHT COLUMN — Predictions & Moderation
# ══════════════════════════════════════════════════════════════
with right_col:

    # ── MODERATION PANEL ────────────────────────────────────────
    if st.session_state.get("detections"):
        st.markdown("#### 🛡️ Content Moderation")
        detections = st.session_state.detections
        mod_result = get_moderation_score(detections)
        
        # Display moderation verdict
        mod_color = "#ff5252" if mod_result["score"] > 60 else "#ffa500" if mod_result["score"] > 40 else "#00c853"
        st.markdown(f"""
        <div style="background:rgba({mod_result['score']/100 * 255},0,0,0.1);border-left:4px solid {mod_color};padding:1rem;border-radius:8px">
            <div style="font-size:24px;margin-bottom:8px">{mod_result['level']}</div>
            <div style="font-size:14px;opacity:0.8">Score: <b>{mod_result['score']}/100</b></div>
            <div style="font-size:13px;opacity:0.7;margin-top:6px">{mod_result['reason']}</div>
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        # Display detected objects with percentages
        st.markdown("#### 📊 Detected Objects")
        
        det_df = pd.DataFrame([
            {
                "Object": d["class"],
                "Confidence %": f"{d['confidence']:.1f}%",
                "Risk": "🔴 High" if any(sus in d["class"].lower() for sus in ["weapon", "gun", "knife"]) else "🟡 Medium" if any(m in d["class"].lower() for m in ["person", "vehicle"]) else "🟢 Low"
            }
            for d in detections[:10]  # Show top 10
        ])
        
        st.dataframe(det_df, use_container_width=True, hide_index=True)
        
        if len(detections) > 10:
            st.info(f"📌 Showing 10 of {len(detections)} detected objects")
        
        st.divider()
    
    # ── TEXT ANALYSIS RESULTS ───────────────────────────────────
    if st.session_state.get("analyze_button") and st.session_state.get("review_text", "").strip():
        review = st.session_state.get("review_text", "")
        rating = st.session_state.get("review_rating", 5)
        
        st.markdown("#### 🧠 Text Analysis Results")
        
        # Recompute analysis
        embedding    = embedder.encode([review])
        prediction   = model.predict(embedding)[0]
        probs        = model.predict_proba(embedding)[0]
        genuine_pct  = round(float(probs[0]) * 100, 1)
        fake_pct     = round(float(probs[1]) * 100, 1)
        confidence   = max(genuine_pct, fake_pct)
        is_fake      = int(prediction) == 1
        spam_words   = detect_spam_words(review)
        gen_signals  = detect_genuine_signals(review)
        word_count   = len(review.split())
        reasons      = build_reasons(review, fake_pct, spam_words, gen_signals, rating, word_count)
        
        # boost fake score if many spam words
        spam_boost = min(len(spam_words) * 3.5, 20)
        display_fake = min(round(fake_pct + spam_boost, 1), 99.0) if is_fake else fake_pct
        display_gen  = round(100 - display_fake, 1)
        
        # Show prediction percentages
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Genuine", f"{display_gen}%", delta=f"{display_gen}%")
        with col2:
            st.metric("Fake", f"{display_fake}%", delta=f"{display_fake}%")
        
        st.markdown("<br>", unsafe_allow_html=True)
        
        # Why this prediction
        if reasons:
            st.markdown("**📋 Reasons:**")
            icon_map = {"bad": "🔴", "good": "🟢", "warn": "🟡"}
            for kind, text_r in reasons:
                st.markdown(f"{icon_map[kind]} {text_r}")
        
        st.divider()
    
    # ── DETECTION REASONS (from previous code) ─────────────────
    analyze = st.session_state.get("analyze_button", False)
    if analyze and st.session_state.get("review_text", "").strip():
        st.markdown("#### 📊 Prediction Details")
        icon_map = {"bad": "🔴", "good": "🟢", "warn": "🟡"}
        css_map  = {"bad": "reason-bad", "good": "reason-good", "warn": "reason-warn"}
        if reasons:
            for kind, text_r in reasons:
                st.markdown(f"""
                <div class="reason-item {css_map[kind]}">
                    {icon_map[kind]} {text_r}
                </div>
                """, unsafe_allow_html=True)
        else:
            st.markdown('<div class="reason-item reason-warn">🟡 No strong signals found either way</div>', unsafe_allow_html=True)

        st.divider()

    # ── Optional features info ─────────────────────────────────
    with st.expander("ℹ️ Available Optional Features", expanded=False):
        features_html = "<ul style='font-size:13px;opacity:0.85'>"
        if YOLO_AVAILABLE and yolo_model:
            features_html += "<li>✅ <b>YOLO Object Detection</b> - Image analysis enabled</li>"
        else:
            features_html += "<li>❌ YOLO Object Detection - Not available</li>"
        
        if text_embeddings is not None:
            features_html += f"<li>✅ <b>Pre-computed Embeddings</b> - {len(text_embeddings)} reviews cached</li>"
        else:
            features_html += "<li>❌ Pre-computed Embeddings - Not available</li>"
        
        features_html += "</ul>"
        st.markdown(features_html, unsafe_allow_html=True)

    st.divider()

    # ── Dataset sample predictions ─────────────────────────────
    st.markdown("#### 📋 Try sample reviews")
    st.caption("Click a sample to load it into the analyzer")

    for i, sample in enumerate(SAMPLE_REVIEWS):
        label_color = "#ff5252" if "Fake" in sample["label"] else "#00c853"
        if st.button(
            f"{'🚨' if 'Fake' in sample['label'] else '✅'} {sample['label']} — \"{sample['text'][:55]}…\"",
            key=f"sample_{i}",
            use_container_width=True
        ):
            st.session_state["loaded_sample"] = sample["text"]
            st.rerun()

    if "loaded_sample" in st.session_state:
        st.info(f"✅ Sample loaded into the text box above. Click **Analyze Review** to run it.")

    st.divider()

    # ── Quick stats legend ─────────────────────────────────────
    st.markdown("#### 📖 How scoring works")
    st.markdown("""
    | Signal | Effect on score |
    |--------|----------------|
    | Spam/hype words | +Fake % |
    | Short review (<20 words) | +Fake % |
    | Excessive `!!!` | +Fake % |
    | ALL CAPS usage | +Fake % |
    | Balanced language | +Genuine % |
    | Detailed review (>80 words) | +Genuine % |
    | Mid-range rating (3-4★) | +Genuine % |
    | NLP model embedding | Base score |
    """)

st.markdown("---")
st.caption("🤖 AI Fake Review Detector · NLP + Spam Analysis + Rating Signals · Multimodal System")