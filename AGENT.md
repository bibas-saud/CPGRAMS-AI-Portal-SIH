# AGENT.md — CPGRAMS AI Portal (Hackathon Build Spec)

You are an autonomous coding agent (opencode). Build the system described below in order,
milestone by milestone. Do not skip the knowledge-document step — the whole system depends
on it. Where a decision isn't specified, prefer the simplest working implementation over a
clever one; this is a hackathon, reliability and a working demo beat completeness.

---

## 0. What we're building

An AI-assisted clone/upgrade of India's CPGRAMS public-grievance portal (pgportal.gov.in).
Citizens report grievances via **text chat** or a **simulated voice call** (browser mic only,
no real telephony) to a conversational agent, in **English or Hindi** (see Section 13). The
agent:

1. Extracts the grievance **category/sub-category** from free-form speech.
2. Asks **targeted follow-up questions** specific to that category until it has enough
   structured data to file the grievance.
3. Routes the grievance to the correct **department**.
4. Computes a **priority score** that rises over time and when duplicate/related
   grievances pile up, and surfaces this on an **officer dashboard**.

---

## 1. Tech stack (fixed)

- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic v2, Alembic for migrations.
- **Database:** PostgreSQL with the **pgvector** extension. Use one Postgres instance for
  both relational data and vector embeddings — do NOT stand up a separate vector DB
  (Pinecone/Weaviate/etc.). This halves your infra work and is enough for a demo dataset.
- **Frontend:** React (Vite), axios — no need for Next.js since this is a pure
  SPA talking to a FastAPI backend.
- **LLM:** Groq (free tier) to start — e.g. `llama-3.3-70b-versatile` for chat/extraction
  and Groq's Whisper endpoint (`whisper-large-v3`) for speech-to-text. **Everything must go
  through a provider-abstraction layer (Section 5) so swapping to OpenAI/Anthropic/local
  models later is a one-line config change, not a rewrite.**
- **TTS (text-to-speech):** Do this **client-side** using the browser's built-in
  `SpeechSynthesis` Web API. It's free, has zero latency/API cost, and is completely
  sufficient for a "simulated call" demo. Do not build a server-side TTS pipeline unless
  Groq's TTS models are confirmed available and you have spare time — it's not worth the
  complexity for the hackathon.

---

## 2. High-level architecture

```
┌─────────────────────┐        ┌──────────────────────────────────────┐
│   React Frontend     │        │              FastAPI Backend          │
│                      │        │                                        │
│  Chat UI  ───────────┼───────▶│ /chat/message  → Conversation Agent   │
│  "Call" UI (mic)     │        │ /chat/audio    → STT → same agent     │
│  (MediaRecorder API) │◀───────┼───(text back; browser does TTS)       │
│                      │        │                                        │
│  Officer Dashboard   │◀───────┼── /officer/complaints?dept=X          │
└──────────────────────┘        │                                        │
                                 │  ┌────────────────────────────────┐  │
                                 │  │  Conversation Agent (core)      │  │
                                 │  │  - loads knowledge JSON         │  │
                                 │  │  - LLM function-calling          │  │
                                 │  │  - session state machine         │  │
                                 │  └────────────────────────────────┘  │
                                 │              │                        │
                                 │  ┌───────────▼───────────┐            │
                                 │  │ Priority Engine         │            │
                                 │  │ Duplicate Detector      │            │
                                 │  └───────────┬───────────┘            │
                                 │              │                        │
                                 │   ┌──────────▼──────────┐             │
                                 │   │ Postgres + pgvector   │             │
                                 │   └──────────────────────┘             │
                                 └──────────────────────────────────────┘
```

---

## 3. Folder structure

```
cpgrams-ai/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py                 # env-driven provider selection
│   │   ├── providers/
│   │   │   ├── base.py               # LLMProvider, STTProvider abstract classes
│   │   │   ├── groq_provider.py
│   │   │   └── factory.py            # get_llm_provider(), get_stt_provider()
│   │   ├── knowledge/
│   │   │   ├── categories.json
│   │   │   ├── targeted_questions.json
│   │   │   ├── category_department_map.json
│   │   │   └── priority_rules.json
│   │   ├── agent/
│   │   │   ├── orchestrator.py       # the state machine described in Section 6
│   │   │   ├── schemas.py            # Pydantic models for function-call outputs
│   │   │   └── prompts.py            # system prompt templates
│   │   ├── services/
│   │   │   ├── complaint_service.py  # all complaint DB writes (create, link, status update)
│   │   │   ├── priority_engine.py
│   │   │   ├── duplicate_detector.py
│   │   │   └── embeddings.py
│   │   ├── models/                   # SQLAlchemy models (schema defined in Section 12)
│   │   ├── routers/
│   │   │   ├── chat.py
│   │   │   ├── officer.py
│   │   │   └── complaints.py
│   │   ├── scripts/
│   │   │   └── seed_demo.py          # pre-load fake complaints so the dashboard looks alive
│   │   └── db.py
│   ├── alembic/
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── i18n/strings.json         # greeting, confirmation template, error strings (Section 13.1)
    │   ├── pages/Chat.jsx
    │   ├── pages/Call.jsx
    │   ├── pages/OfficerDashboard.jsx
    │   └── api/client.js
    └── package.json
```

---

## 4. Knowledge documents (build these FIRST, before any agent code)

These are plain **structured JSON**, not free-text documents fed into a RAG/vector
retriever. Reasoning: the category list, question sets, and department map are small,
finite, and must never be hallucinated — a deterministic lookup the LLM is given inside
its system prompt (or via a function-calling schema) is far more reliable than vector
retrieval for this part. **Reserve the vector DB for duplicate-complaint detection only
(Section 7) — not for these three documents.**

### 4.1 `categories.json`

Use these 10 categories as your seed set (representative of real CPGRAMS grievance
volume — pension, banking, income tax, railways, police, municipal, electricity, PDS,
labour, passport are consistently among the highest-volume ministries/departments in
DARPG's monthly CPGRAMS reports). Expand later if time allows.

Every category and subcategory has an **English and Hindi display label**. The `id` is
the only thing used internally for routing/logic — never match or store on the
translated text. **The file below is complete — copy it verbatim. Do not abbreviate,
do not generate "remaining" categories, and do not change the `{"id", "en", "hi"}`
subcategory shape** — every downstream stage (category validation, Section 13 language
rendering, the confirm-summary template) depends on every entry having exactly this shape.

```json
[
  {
    "id": "pension",
    "name_en": "Pension & Retirement Benefits",
    "name_hi": "पेंशन और सेवानिवृत्ति लाभ",
    "subcategories": [
      {"id": "pension_not_credited", "en": "Pension not credited", "hi": "पेंशन जमा नहीं हुई"},
      {"id": "ppo_issues", "en": "PPO issues", "hi": "पीपीओ संबंधी समस्या"},
      {"id": "family_pension", "en": "Family pension", "hi": "पारिवारिक पेंशन"},
      {"id": "commutation", "en": "Commutation of pension", "hi": "पेंशन का कम्यूटेशन (एकमुश्त भुगतान)"},
      {"id": "gratuity_delay", "en": "Gratuity delay", "hi": "ग्रेच्युटी में देरी"}
    ]
  },
  {
    "id": "banking",
    "name_en": "Banking & Financial Services",
    "name_hi": "बैंकिंग और वित्तीय सेवाएं",
    "subcategories": [
      {"id": "card_fraud", "en": "ATM/Card fraud", "hi": "एटीएम/कार्ड धोखाधड़ी"},
      {"id": "loan_delay", "en": "Loan disbursement delay", "hi": "ऋण वितरण में देरी"},
      {"id": "account_freeze", "en": "Account freeze", "hi": "खाता फ्रीज"},
      {"id": "kyc_issues", "en": "KYC issues", "hi": "केवाईसी समस्या"},
      {"id": "wrong_charges", "en": "Wrong deduction of charges", "hi": "गलत शुल्क कटौती"}
    ]
  },
  {
    "id": "income_tax",
    "name_en": "Income Tax",
    "name_hi": "आयकर",
    "subcategories": [
      {"id": "refund_delay", "en": "Refund delay", "hi": "रिफंड में देरी"},
      {"id": "pan_correction", "en": "PAN correction", "hi": "पैन में सुधार"},
      {"id": "tds_mismatch", "en": "TDS mismatch", "hi": "टीडीएस बेमेल"},
      {"id": "notice_dispute", "en": "Notice/demand dispute", "hi": "नोटिस या मांग संबंधी विवाद"}
    ]
  },
  {
    "id": "railways",
    "name_en": "Railways",
    "name_hi": "रेलवे",
    "subcategories": [
      {"id": "ticket_refund", "en": "Ticket refund", "hi": "टिकट रिफंड"},
      {"id": "train_delay", "en": "Train delay/cancellation", "hi": "ट्रेन में देरी या रद्द होना"},
      {"id": "cleanliness", "en": "Cleanliness/hygiene", "hi": "सफाई और स्वच्छता"},
      {"id": "staff_misbehavior", "en": "Staff misbehavior", "hi": "कर्मचारियों का दुर्व्यवहार"},
      {"id": "luggage_theft", "en": "Luggage theft", "hi": "सामान चोरी"}
    ]
  },
  {
    "id": "police",
    "name_en": "Police & Law and Order",
    "name_hi": "पुलिस और कानून-व्यवस्था",
    "subcategories": [
      {"id": "fir_not_registered", "en": "FIR not registered", "hi": "एफआईआर दर्ज नहीं होना"},
      {"id": "harassment", "en": "Harassment complaint", "hi": "उत्पीड़न की शिकायत"},
      {"id": "missing_person", "en": "Missing person", "hi": "गुमशुदा व्यक्ति"},
      {"id": "cybercrime", "en": "Cybercrime", "hi": "साइबर अपराध"},
      {"id": "traffic_dispute", "en": "Traffic violation dispute", "hi": "यातायात उल्लंघन विवाद"}
    ]
  },
  {
    "id": "municipal",
    "name_en": "Municipal Services",
    "name_hi": "नगरपालिका सेवाएं",
    "subcategories": [
      {"id": "garbage", "en": "Garbage/sanitation", "hi": "कूड़ा और स्वच्छता"},
      {"id": "potholes", "en": "Road/pothole damage", "hi": "सड़क और गड्ढों की क्षति"},
      {"id": "streetlight", "en": "Streetlight not working", "hi": "स्ट्रीट लाइट खराब या बंद"},
      {"id": "illegal_construction", "en": "Illegal construction", "hi": "अवैध निर्माण"},
      {"id": "stray_animals", "en": "Stray animal menace", "hi": "आवारा पशुओं की परेशानी"}
    ]
  },
  {
    "id": "electricity",
    "name_en": "Electricity Supply",
    "name_hi": "बिजली आपूर्ति",
    "subcategories": [
      {"id": "power_outage", "en": "Power outage", "hi": "बिजली गुल होना"},
      {"id": "meter_dispute", "en": "Meter reading dispute", "hi": "मीटर रीडिंग विवाद"},
      {"id": "new_connection", "en": "New connection delay", "hi": "नए कनेक्शन में देरी"},
      {"id": "billing_error", "en": "Billing error", "hi": "बिल में त्रुटि"},
      {"id": "transformer_fault", "en": "Transformer fault", "hi": "ट्रांसफॉर्मर खराबी"}
    ]
  },
  {
    "id": "pds",
    "name_en": "Public Distribution System (Ration)",
    "name_hi": "सार्वजनिक वितरण प्रणाली (राशन)",
    "subcategories": [
      {"id": "ration_card", "en": "Ration card issue", "hi": "राशन कार्ड संबंधी समस्या"},
      {"id": "goods_unavailable", "en": "Non-availability of goods", "hi": "सामान उपलब्ध नहीं"},
      {"id": "dealer_overcharging", "en": "Dealer overcharging", "hi": "डीलर द्वारा अधिक वसूली"},
      {"id": "aadhaar_link", "en": "Card not linked (Aadhaar)", "hi": "कार्ड आधार से लिंक नहीं"}
    ]
  },
  {
    "id": "labour",
    "name_en": "Employment & Labour",
    "name_hi": "रोजगार और श्रम",
    "subcategories": [
      {"id": "epf_delay", "en": "EPF withdrawal delay", "hi": "ईपीएफ निकासी में देरी"},
      {"id": "wages_unpaid", "en": "Wages not paid", "hi": "वेतन या मजदूरी नहीं मिली"},
      {"id": "workplace_safety", "en": "Workplace safety", "hi": "कार्यस्थल की सुरक्षा"},
      {"id": "unemployment_benefit", "en": "Unemployment benefit", "hi": "बेरोजगारी भत्ता"},
      {"id": "esi_issues", "en": "ESI issues", "hi": "ईएसआई संबंधी समस्या"}
    ]
  },
  {
    "id": "passport",
    "name_en": "Passport & Visa Services",
    "name_hi": "पासपोर्ट और वीज़ा सेवाएं",
    "subcategories": [
      {"id": "application_delay", "en": "Application delay", "hi": "आवेदन में देरी"},
      {"id": "police_verification", "en": "Police verification stuck", "hi": "पुलिस सत्यापन अटका हुआ"},
      {"id": "appointment_issues", "en": "Appointment unavailability", "hi": "अपॉइंटमेंट नहीं मिलना"},
      {"id": "document_rejection", "en": "Document rejection", "hi": "दस्तावेज़ अस्वीकृत"}
    ]
  }
]
```

### 4.2 `targeted_questions.json`

One entry per category. Each field has a `key` (used as the SQL/JSON storage key),
a `question_en` and `question_hi` (the agent picks the one matching `session.language`,
and may rephrase it conversationally — see Section 6 — but must obtain the underlying
value), and `required` (bool).

```json
{
  "electricity": {
    "fields": [
      {"key": "location", "question_en": "What is the exact address or area where this is happening?", "question_hi": "यह समस्या किस पते या क्षेत्र में हो रही है?", "required": true},
      {"key": "consumer_id", "question_en": "Do you have your electricity consumer/account number?", "question_hi": "क्या आपके पास बिजली उपभोक्ता/खाता संख्या है?", "required": false},
      {"key": "duration", "question_en": "How long has this been going on?", "question_hi": "यह समस्या कब से चल रही है?", "required": true},
      {"key": "prior_complaint", "question_en": "Have you already complained to the local office? Any reference number?", "question_hi": "क्या आपने स्थानीय कार्यालय में पहले ही शिकायत की है? कोई संदर्भ संख्या?", "required": false}
    ]
  },
  "pension": {
    "fields": [
      {"key": "ppo_number", "question_en": "What is your PPO (Pension Payment Order) number, if you have it?", "question_hi": "यदि आपके पास हो, तो आपका पीपीओ नंबर क्या है?", "required": false},
      {"key": "department", "question_en": "Which department or ministry did you retire from?", "question_hi": "आप किस विभाग या मंत्रालय से सेवानिवृत्त हुए हैं?", "required": true},
      {"key": "issue_since", "question_en": "Since when has this issue been occurring?", "question_hi": "यह समस्या कब से हो रही है?", "required": true},
      {"key": "bank_details", "question_en": "Which bank and branch is your pension account with?", "question_hi": "आपका पेंशन खाता किस बैंक और शाखा में है?", "required": false}
    ]
  },
  "banking": {
    "fields": [
      {"key": "bank_name", "question_en": "Which bank is your account with?", "question_hi": "आपका खाता किस बैंक में है?", "required": true},
      {"key": "branch_or_city", "question_en": "Which branch or city?", "question_hi": "कौन सी शाखा या शहर?", "required": false},
      {"key": "when_occurred", "question_en": "When did this happen (date or month)?", "question_hi": "यह कब हुआ (तारीख या महीना)?", "required": true},
      {"key": "amount_involved", "question_en": "Roughly how much money is involved?", "question_hi": "लगभग कितनी राशि शामिल है?", "required": false},
      {"key": "reference_number", "question_en": "Any transaction ID or previous complaint number?", "question_hi": "कोई लेनदेन आईडी या पिछली शिकायत संख्या?", "required": false}
    ]
  },
  "income_tax": {
    "fields": [
      {"key": "pan_number", "question_en": "What is your PAN number, if you have it handy?", "question_hi": "यदि आपके पास हो, तो आपका पैन नंबर क्या है?", "required": false},
      {"key": "assessment_year", "question_en": "Which financial or assessment year does this relate to?", "question_hi": "यह किस वित्त या मूल्यांकन वर्ष से संबंधित है?", "required": false},
      {"key": "issue_since", "question_en": "Since when are you facing this issue?", "question_hi": "यह समस्या कब से हो रही है?", "required": true},
      {"key": "notice_reference", "question_en": "If you received a notice, what is its reference number?", "question_hi": "यदि आपको नोटिस मिला है, तो उसका संदर्भ नंबर क्या है?", "required": false}
    ]
  },
  "railways": {
    "fields": [
      {"key": "train_and_date", "question_en": "Which train and on what date was your journey?", "question_hi": "आपकी यात्रा कौन सी ट्रेन से और किस तारीख को थी?", "required": true},
      {"key": "pnr_number", "question_en": "Do you have the PNR number?", "question_hi": "क्या आपके पास पीएनआर नंबर है?", "required": false},
      {"key": "station", "question_en": "At which station or where in the train did this happen?", "question_hi": "यह किस स्टेशन पर या ट्रेन में कहां हुआ?", "required": true},
      {"key": "prior_complaint", "question_en": "Have you already complained to railway staff or Rail Madad? Any reference?", "question_hi": "क्या आपने रेलवे कर्मचारियों या रेल मदद को पहले ही बता दिया है? कोई संदर्भ?", "required": false}
    ]
  },
  "police": {
    "fields": [
      {"key": "location", "question_en": "Where exactly did this incident happen (area, city)?", "question_hi": "यह घटना ठीक कहां हुई (क्षेत्र, शहर)?", "required": true},
      {"key": "date_time", "question_en": "When did it happen (date and approximate time)?", "question_hi": "यह कब हुई (तारीख और लगभग समय)?", "required": true},
      {"key": "fir_attempted", "question_en": "Have you approached the local police station? What happened?", "question_hi": "क्या आप स्थानीय पुलिस थाने गए हैं? क्या हुआ?", "required": false}
    ]
  },
  "municipal": {
    "fields": [
      {"key": "location", "question_en": "What is the exact address, area or nearest landmark?", "question_hi": "सटीक पता, क्षेत्र या निकटतम पहचान चिह्न क्या है?", "required": true},
      {"key": "ward_or_zone", "question_en": "Do you know your ward or zone number?", "question_hi": "क्या आप अपना वार्ड या ज़ोन नंबर जानते हैं?", "required": false},
      {"key": "issue_since", "question_en": "How long has this been going on?", "question_hi": "यह समस्या कब से चल रही है?", "required": true},
      {"key": "prior_complaint", "question_en": "Have you complained to the municipal office before? Reference number?", "question_hi": "क्या आपने पहले नगरपालिका कार्यालय में शिकायत की है? संदर्भ संख्या?", "required": false}
    ]
  },
  "pds": {
    "fields": [
      {"key": "shop_or_area", "question_en": "Which ration shop or area is this about?", "question_hi": "यह किस राशन दुकान या क्षेत्र के बारे में है?", "required": true},
      {"key": "ration_card_number", "question_en": "What is your ration card number, if you have it?", "question_hi": "यदि आपके पास हो, तो आपका राशन कार्ड नंबर क्या है?", "required": false},
      {"key": "issue_since", "question_en": "Since when has this been happening?", "question_hi": "यह समस्या कब से हो रही है?", "required": true}
    ]
  },
  "labour": {
    "fields": [
      {"key": "employer", "question_en": "Which company or employer is this about?", "question_hi": "यह किस कंपनी या नियोक्ता के बारे में है?", "required": true},
      {"key": "workplace_location", "question_en": "Where is the workplace located (city/area)?", "question_hi": "कार्यस्थल कहां स्थित है (शहर/क्षेत्र)?", "required": true},
      {"key": "issue_since", "question_en": "Since when have you been facing this?", "question_hi": "यह समस्या कब से हो रही है?", "required": true}
    ]
  },
  "passport": {
    "fields": [
      {"key": "file_number", "question_en": "Do you have your passport application file number?", "question_hi": "क्या आपके पास पासपोर्ट आवेदन फ़ाइल नंबर है?", "required": false},
      {"key": "passport_office", "question_en": "Which Passport Seva Kendra or regional office is handling it?", "question_hi": "कौन सा पासपोर्ट सेवा केंद्र या क्षेत्रीय कार्यालय इसे संभाल रहा है?", "required": true},
      {"key": "applied_on", "question_en": "When did you apply?", "question_hi": "आपने आवेदन कब किया था?", "required": true}
    ]
  }
}
```

Notes:

- **No placeholder entries remain** — this file is complete and must be copied verbatim, like
  `categories.json`.
- Every location-sensitive category has a location-ish required field (`location`, `station`,
  `shop_or_area`, `workplace_location`). On filing, the duplicate detector normalizes this
  field (plus any pincode the user mentioned) into the `pincode_or_area` column used by the
  Section 7 metadata filter.
- On category lock, `missing_required_fields` is initialized to that category's
  `required: true` keys minus whatever is already in `collected_fields`. The GATHERING loop
  terminates when this list is empty — optional fields never block filing.
- Keys are stable storage identifiers (SQL/JSON keys) — never translated, never rephrased by
  the LLM. Only `question_en`/`question_hi` display text may be conversationalized.

### 4.3 `category_department_map.json`

```json
{
  "pension": {"department": "Department of Pension & Pensioners' Welfare", "sla_days": 21},
  "banking": {"department": "Department of Financial Services", "sla_days": 21},
  "income_tax": {"department": "Central Board of Direct Taxes", "sla_days": 30},
  "railways": {"department": "Ministry of Railways", "sla_days": 15},
  "police": {"department": "State Police Grievance Cell", "sla_days": 7},
  "municipal": {"department": "Urban Local Body / Municipal Corporation", "sla_days": 10},
  "electricity": {"department": "State Electricity Distribution Board", "sla_days": 5},
  "pds": {"department": "Department of Food & Public Distribution", "sla_days": 10},
  "labour": {"department": "Ministry of Labour & Employment", "sla_days": 21},
  "passport": {"department": "Ministry of External Affairs (Passport Seva)", "sla_days": 15}
}
```

### 4.4 `priority_rules.json`

Base weight per category (higher = more urgent by nature) + keyword severity boosts +
decay/duplicate constants used by the priority engine (Section 8).

```json
{
  "base_weight": {
    "police": 9, "electricity": 6, "pds": 6, "railways": 5,
    "municipal": 5, "labour": 5, "banking": 5, "pension": 4,
    "passport": 4, "income_tax": 3
  },
  "severity_keywords_en": {
    "life-threatening": 10, "safety": 8, "fraud": 7, "children": 7,
    "elderly": 5, "no response": 3, "repeated": 3
  },
  "severity_keywords_hi": {
    "जानलेवा": 10, "सुरक्षा": 8, "धोखाधड़ी": 7, "बच्चे": 7,
    "बुज़ुर्ग": 5, "कोई जवाब नहीं": 3, "बार-बार": 3
  },
  "time_decay": {"points_per_day_waiting": 0.5, "max_time_points": 15},
  "duplicate_boost": {"points_per_linked_complaint": 4, "max_duplicate_points": 20}
}
```

---

## 5. Provider abstraction layer (LLM/STT — build this before the agent)

```python
# providers/base.py
class LLMProvider(ABC):
    @abstractmethod
    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict: ...
    # returns {"content": str|None, "tool_calls": list|None}

class STTProvider(ABC):
    @abstractmethod
    def transcribe(self, audio_bytes: bytes, mime_type: str) -> str: ...
```

- `GroqLLMProvider` wraps Groq's OpenAI-compatible `/openai/v1/chat/completions`
  endpoint (Groq's SDK is a drop-in OpenAI client with `base_url` swapped) — use
  `llama-3.3-70b-versatile` (or the current best Groq tool-calling model — verify in
  Groq's docs at build time, model availability changes) with `tools=[...]` for the
  structured-extraction calls in Section 6.
- `GroqSTTProvider` wraps Groq's Whisper endpoint (`whisper-large-v3`, which is
  multilingual and handles Hindi natively). Pass the `language` param explicitly
  (`"en"` or `"hi"`) from `session.language` rather than relying on auto-detect —
  auto-detect is more failure-prone mid-conversation and explicit is one param.
- `providers/factory.py` reads `LLM_PROVIDER` / `LLM_MODEL` / `STT_PROVIDER` from env
  vars (via `config.py`, using `pydantic-settings`) and returns the right instance.
  **No other file in the codebase should import Groq's SDK directly** — always go
  through `get_llm_provider()` / `get_stt_provider()`. This is what makes the "swap
  providers later" requirement actually true.
- **Provider-failure fallback (demo insurance):** the free Groq tier rate-limits and
  occasionally 429s at the worst moment. Every LLM/STT call site must wrap the provider
  call: retry once after ~1s on a timeout/429/5xx, and if that also fails, return a
  **templated** "Sorry, I'm having trouble right now — please try again in a moment."
  string pulled from `i18n/strings.json` (`"network_error"` key, Section 13.1) in the
  session's language, leaving the session stage unchanged. A provider outage must never
  crash the process or produce a 500 the user sees — it degrades to a retryable turn.

---

## 6. Conversation agent — state machine

Session state (keep in memory per session id for the hackathon — Redis is optional
polish, not required). **In-memory sessions break silently if uvicorn runs with more
than one worker** — run `uvicorn app.main:app` with the default single worker and do
not pass `--workers`; if you later move sessions to Redis or the DB, this constraint
disappears. Also: after filing, the transcript is persisted to the complaint row
(Section 12), so a backend restart mid-demo only loses conversations that never filed.

```python
class SessionState(BaseModel):
    session_id: str
    language: Literal["en", "hi"] = "en"   # set by the language toggle, see Section 13
    stage: Literal["LANGUAGE_SELECT", "AWAITING_FIRST_MESSAGE", "IDENTIFYING_CATEGORY",
                    "GATHERING_FIELDS", "CONFIRMING", "DONE"]
    category: str | None = None
    subcategory: str | None = None
    collected_fields: dict[str, str] = {}
    missing_required_fields: list[str] = []
    transcript: list[dict] = []   # full message history for LLM context
```

**Stage `LANGUAGE_SELECT`:** User taps "English" or "हिंदी" (Section 13). The frontend
calls `POST /chat/session {language}` (Section 9), which creates the session with
`session.language` set. No LLM call.

**Stage 0 — `AWAITING_FIRST_MESSAGE`:** Frontend renders the greeting for
`session.language` (pulled from `i18n/strings.json`, Section 13) as a hardcoded string.
No LLM call happens. This applies to both chat and the simulated call (in the call UI,
this line is spoken via browser `SpeechSynthesis` using a voice matching the selected
language, not sent to any API — never spend a token or a Groq call on a static line).

**Stage 1 — `IDENTIFYING_CATEGORY`:** On the user's first real message, call the LLM with
a system prompt that includes the full `categories.json` list and a **tool/function
definition** like:

```json
{
  "name": "extract_category",
  "parameters": {
    "category_id": "string, must be one of the category ids provided, or null",
    "subcategory": "string or null",
    "confidence": "float 0-1",
    "extracted_fields": "object of any field values already mentioned in the message",
    "clarifying_question": "string — natural follow-up if category is unclear or null if confident"
  }
}
```

Forcing a function call (not free text) is what prevents the model from inventing a
category that isn't in your list — always validate `category_id` against
`categories.json` server-side and reject/retry if it doesn't match, and validate
`subcategory` the same way (it must be an `id` from that category's `subcategories`
list). If `confidence < 0.6` or `category_id` is null, respond with
`clarifying_question` and stay in this stage.

**Escalation for a stuck stage:** after two failed clarifying rounds in a row (still
low confidence or null category), stop asking free-form questions and send a
templated "Please pick the closest category:" message while the frontend renders the
10 categories as **clickable chips** (localized `name_en`/`name_hi` straight from
`categories.json`). A tap locks the category deterministically — no LLM involved —
so a confused demo user can always make progress.

**Fast path:** if the user's first message is detailed enough that Stage 1's
`extracted_fields` covers every required field for the identified category, skip
Stage 2 entirely and go straight to `CONFIRMING` (and if the category needs no
required fields at all, `CONFIRMING` can be the first stop after Stage 1 — never
loop through an empty `GATHERING_FIELDS`).

Because field keys aren't known until the category is locked, treat Stage-1
`extracted_fields` as raw notes: stash them on the session and include them in the
first Stage-2 extraction prompt so the model maps them onto the real keys (e.g.
"I live on MG Road" from Stage 1 becomes `collected_fields["location"]` in Stage 2).

**Stage 2 — `GATHERING_FIELDS`:** Once category is locked, load that category's field
list from `targeted_questions.json`. On every turn, call the LLM with a tool definition
that takes the user's latest message + the list of still-missing fields, and returns
which fields were just filled (`extracted_fields`) plus a natural next message
(`next_utterance`) that asks for the next 1–2 missing required fields — **instruct the
model explicitly not to ask about fields already in `collected_fields`, and not to
invent questions outside the ones listed for this category.** This is what keeps the
conversation from feeling like a rigid form while staying grounded. Loop until
`missing_required_fields` (required only) is empty.

**Stage 3 — `CONFIRMING`:** Have the LLM (or a plain template — safer, no hallucination
risk) read back a summary: *"To confirm: [category] — [subcategory] at [location],
ongoing for [duration]. Should I file this?"* On user confirmation, move to
`DONE` and call the pipeline in Sections 7–8. On correction, go back to Stage 2 for the
corrected field only.

**Stage 4 — `DONE`:** Send back a **templated** (non-LLM) confirmation message
containing the real complaint ID, department, and SLA days pulled straight from the DB
write result — never let the LLM generate the ID or department name itself, since it
can hallucinate digits/names here and this is the one message users will screenshot.

The **exact same orchestrator functions** should power both `/chat/message` (text in,
text out) and `/chat/audio` (audio in → STT → same function → text out, frontend does
TTS). Do not fork the logic.

---

## 7. Duplicate / related-complaint detection

1. Before saving a complaint, have the LLM (or a simple template) produce a short,
   **normalized incident summary, always written in English regardless of the
   conversation's language** — e.g. a Hindi complaint about the same streetlight outage
   should still produce `"Streetlight outage, MG Road Sector 4, Pune"`. This is what
   lets an English complaint and a Hindi complaint about the same issue cluster
   together — do NOT embed the raw conversation transcript, it embeds poorly and
   produces noisy matches, and never embed each language separately.
   **The same LLM call also returns `pincode_or_area`**: a 6-digit pincode if the user
   gave one anywhere in the conversation, otherwise a normalized locality string
   (lowercased, landmarks/district/city suffixes stripped — `"mg road sector 4"`), or
   `null` if no location was ever given. This is the only source of the
   `pincode_or_area` column — do not copy the raw free-text `location` field, exact
   string equality on it would match almost nothing.
2. Embed that English summary (`services/embeddings.py` — again behind the provider
   abstraction; Groq doesn't currently offer embeddings, so use a local
   `sentence-transformers` model for this step — it's free and runs locally. Since the
   summary is always normalized to English before embedding, a plain English model
   (`all-MiniLM-L6-v2`) is sufficient — you do NOT need a multilingual embedding model
   as long as step 1 is enforced consistently).
3. Store the embedding in a pgvector column on the `complaints` table alongside metadata
   columns (`category_id`, `pincode_or_area`, `created_at` — see Section 12).
4. On a new complaint, run a **metadata-filtered ANN search**: `WHERE category = X AND
   pincode_or_area = Y ORDER BY embedding <-> :new_embedding LIMIT 5` (pgvector's `<->`
   operator). Filtering by category+location *before* the vector search both improves
   accuracy and is much cheaper than a global search. If the new complaint's
   `pincode_or_area` is null, filter by category only.
5. If the top match's cosine distance is below your threshold (start at 0.15 distance /
   0.85 similarity and tune during testing), **do not merge the complaints into one
   record.** Instead, link to a **canonical primary**:
   - Save the new complaint normally.
   - Set the new complaint's `primary_complaint_id` to the match's primary — i.e. the
     match's own `primary_complaint_id` if it has one, otherwise the match's ID.
   - Append the new ID to `linked_complaint_ids` on the **primary only** and increment
     only the primary's `linked_count` (used by the priority engine). This keeps a
     3-complaint chain from double-counting across every pair, which symmetric
     list-appending would do.
   - Tag the new complaint `"possibly related — review"` for the officer, rather than
     presenting it as a confirmed duplicate — two similar-sounding reports at the same
     location are not always the same underlying issue, and an officer should make
     that call, not the system.

---

## 8. Priority engine

Recompute on read (e.g. when the officer dashboard queries), not via a background job —
much simpler for a hackathon and always accurate:

```python
def compute_base_priority(complaint, rules) -> float:
    """Called ONCE at filing time; result is stored on the row as base_priority."""
    base = rules["base_weight"][complaint.category_id]
    text = (complaint.raw_text + " " + complaint.english_summary).lower()
    severity = sum(
        weight
        for keyword_set in (rules["severity_keywords_en"], rules["severity_keywords_hi"])
        for kw, weight in keyword_set.items()
        if kw in text
    )
    return base + severity

def compute_live_priority(complaint, rules, now) -> float:
    """Called at query time (officer dashboard read). Never persisted."""
    days_waiting = (now - complaint.created_at).days
    time_points = min(days_waiting * rules["time_decay"]["points_per_day_waiting"],
                       rules["time_decay"]["max_time_points"])
    dup_points = min(complaint.linked_count * rules["duplicate_boost"]["points_per_linked_complaint"],
                      rules["duplicate_boost"]["max_duplicate_points"])
    return complaint.base_priority + time_points + dup_points
```

Two deliberate changes from a naive implementation:

- **Severity scans BOTH keyword lists** against `raw_text + english_summary`, not just
  the one matching `complaint.language`. Indian users code-switch freely — a Hinglish
  complaint filed as Hindi that contains the word "fraud" must still score those 7
  points, and the English summary (Section 7) makes the scan language-agnostic.
- **The split is hard:** `compute_base_priority` writes `base_priority` at filing time;
  `compute_live_priority` adds only time/dup points at read time. The dashboard always
  reflects "priority right now" without a cron job rewriting rows, and the stored base
  stays stable as the audit record even as time passes.

---

## 9. API endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/health` | GET | liveness probe — always returns 200 |
| `/chat/session` | POST | `{language: "en"\|"hi"}` → creates in-memory session → `{session_id, stage}` |
| `/chat/message` | POST | `{session_id, text}` → orchestrator → `{reply, stage}` |
| `/chat/audio` | POST | multipart `file` **+ `session_id` form field** → STT → same orchestrator → `{reply, stage, user_text}` |
| `/complaints/{id}` | GET | citizen-facing status lookup |
| `/officer/complaints?department=X` | GET | list, sorted by live-computed priority desc |
| `/officer/complaints/{id}` | GET | detail: full transcript, `collected_fields`, English summary, linked complaints |
| `/officer/complaints/{id}/status` | PATCH | officer updates status (one of the enum in Section 12) |

Implementation notes:

- **`POST /chat/session` is the only way into the state machine** — `session.language`
  lives server-side (Section 6), so the frontend must create the session with its
  chosen language before its first `/chat/message`. The frontend renders the greeting
  itself from `i18n/strings.json`; the session endpoint just opens the door.
- **`/chat/audio` echoes `user_text`** (the STT transcript) alongside `reply` so the
  call UI can show the user what the system heard — it builds trust and makes STT
  failures diagnosable on stage.
- **CORS:** the Vite dev server (port 5173) talks to FastAPI (port 8000) cross-origin —
  add `fastapi.middleware.cors.CORSMiddleware` with `allow_origins=["http://localhost:5173"]`
  (and `allow_methods=["*"]`, `allow_headers=["*"]`) in `main.py` or every frontend
  request fails with a browser-side CORS error that looks nothing like the actual cause.
- **No auth on `/officer/*`** — deliberate for the hackathon (closed-room demo). Note it
  in the README as a known limitation rather than inventing a login flow you'll never
  use on stage.

---

## 10. Frontend

- **Language toggle:** shown before anything else, on both Chat and Call pages — two
  buttons, "English" / "हिंदी". Sets `session.language` and immediately swaps the static
  greeting/UI strings (Section 13). Don't make this a chat message; it's a UI control.
- **Chat page:** standard message list + input box. First bot bubble is hardcoded, not
  fetched.
- **Call page:** big mic button → `MediaRecorder` records a clip on press-and-hold or
  silence-detection → POSTs to `/chat/audio` → reply text is spoken via
  `window.speechSynthesis.speak(new SpeechSynthesisUtterance(reply))`. Show the
  returned `user_text` as a small "I heard: …" caption (Section 9) plus a simple
  waveform/"listening…"/"thinking…" indicator — this sells the "call" illusion far more
  than actual telephony would for a demo. **The mic API only works in a secure context**
  — localhost is fine, but if you demo from another device (e.g. a phone), you must
  serve the frontend over https (e.g. `vite --host` behind a quick tunnel); `getUserMedia`
  silently fails on plain http.
- **Officer dashboard:** table sorted by live priority, columns: ID, category, location,
  days waiting, linked complaints count, priority score, AI summary (EN), status. The
  English summary column (labelled as an AI-generated summary, never as the citizen's
  words — Section 13.6) lets an officer grasp a Hindi complaint at a glance. Clicking a
  row opens `GET /officer/complaints/{id}` and shows the full transcript + collected
  fields.

---

## 11. Suggested build order (hackathon time management)

1. Knowledge JSON files (Section 4) — get these right first, everything depends on them.
2. Postgres via the `pgvector/pgvector:pg16` Docker image (extension preinstalled —
   vanilla `postgres` images require a manual compile), `CREATE EXTENSION vector;`,
   schema per Section 12, SQLAlchemy models, Alembic migration.
3. Provider abstraction + Groq adapters (LLM + STT) — test with a raw curl/script before
   wiring into the agent.
4. Conversation orchestrator, chat-only, Stage 0→4, no voice yet. Test end-to-end via
   `/chat/message` with curl/Postman.
5. Priority engine + duplicate detector, tested with 2–3 seeded fake complaints.
6. Officer dashboard API + frontend page (this is your "wow" screen for judges).
7. React chat frontend.
8. Voice: MediaRecorder + `/chat/audio` + browser TTS.
9. Polish: loading states, error handling, seed demo data script (`backend/scripts/seed_demo.py`)
   with a handful of pre-loaded complaints across categories/priorities so the dashboard
   looks alive on stage without live-filing 10 complaints during the demo. Also
   **pre-download the embedding model during setup**
   (`python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2').encode(['warmup'])"`)
   — its first-use download would otherwise stall the first filing mid-demo.

---

## 12. Database schema

One table is enough for this system. Column list is authoritative — build the
SQLAlchemy model and Alembic migration exactly from this:

```sql
CREATE TABLE complaints (
    complaint_id         TEXT PRIMARY KEY,     -- "CRG-YYYY-XXXXX", generated in app code
    category_id          TEXT NOT NULL,        -- id from categories.json
    subcategory_id       TEXT,                 -- id from that category's subcategories
    department           TEXT NOT NULL,        -- copied from category_department_map.json at filing
    sla_days             INT NOT NULL,         -- ditto
    language             TEXT NOT NULL,        -- "en" | "hi" (Section 13.6)
    transcript           JSONB NOT NULL,       -- original full transcript, record of truth
    raw_text             TEXT NOT NULL,        -- concatenated user utterances (severity scan)
    collected_fields     JSONB NOT NULL,       -- {"location": "...", "duration": "...", ...}
    english_summary      TEXT NOT NULL,        -- LLM-normalized (Section 7); embedding input
    pincode_or_area      TEXT,                 -- LLM-normalized at filing (Section 7); nullable
    status               TEXT NOT NULL DEFAULT 'filed',  -- filed | in_progress | resolved
    embedding            vector(384),          -- all-MiniLM-L6-v2 output
    primary_complaint_id TEXT,                 -- set only by the Section 7 linker (nullable)
    linked_complaint_ids JSONB NOT NULL DEFAULT '[]',
    linked_count         INT NOT NULL DEFAULT 0,
    base_priority        FLOAT NOT NULL,       -- Section 8: base + severity, frozen at filing
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Rules:

- **Complaint IDs are generated in application code** as `CRG-` + year + `-` + 5 random
  digits (e.g. `CRG-2026-48213`) — a DB serial leaks row counts and looks ugly in the
  Stage-4 confirmation the user screenshots. Check uniqueness on insert; regenerate on
  the astronomically unlikely collision.
- Use the `pgvector` Python package's `Vector(384)` type on the SQLAlchemy model so
  Alembic emits the right DDL.
- No vector index is needed at demo scale (a few hundred rows seq-scan in
  milliseconds); if you add one anyway, use `USING hnsw (embedding vector_cosine_ops)`.
- Sessions are **not** a table — they stay in memory (Section 6). `transcript` is
  persisted to the complaint row once, at filing.
- `status` is a closed enum: `filed → in_progress → resolved`. The PATCH endpoint
  (Section 9) must reject anything outside it.

---

## 13. Multilingual support (English + Hindi)

Design principle: **language is an explicit, user-set toggle, not auto-detected.**
Auto-detecting language from a short first utterance is a common failure point in a live
demo (a one-word reply, a proper noun, or a code-switched sentence throws it off) —
picking a language up front is one tap and removes an entire failure mode.

1. **Static strings** (the Stage-0 greeting, Stage-4 confirmation template, button
   labels, error messages) live in a small `i18n/strings.json`:
   ```json
   {
     "greeting": {"en": "Hello, what is your complaint?", "hi": "नमस्ते, आपकी शिकायत क्या है?"},
     "confirmed": {"en": "Your complaint has been filed. ID: {id}, Department: {dept}, Expected resolution: {sla} days.",
                   "hi": "आपकी शिकायत दर्ज कर ली गई है। आईडी: {id}, विभाग: {dept}, अपेक्षित समाधान: {sla} दिन।"},
     "network_error": {"en": "Sorry, I'm having trouble right now — please try again in a moment.",
                       "hi": "क्षमा करें, अभी कुछ तकनीकी समस्या है — कृपया थोड़ी देर में पुनः प्रयास करें।"},
     "pick_category": {"en": "Please pick the closest category:", "hi": "कृपया सबसे नज़दीकी श्रेणी चुनें:"}
   }
   ```
   (`network_error` is what Section 5's provider-failure fallback returns;
   `pick_category` accompanies the Section 6 category chips escalation. The frontend
   picks the right string by `session.language` — never round-trip these
   through the LLM.)
2. **LLM turns:** the system prompt for every Stage 1–3 call must include an explicit
   instruction, e.g. `"Respond only in {Hindi|English}, matching the user's selected
   language, regardless of what language the user code-switches into."` Real Indian
   users will frequently mix Hindi and English in the same sentence (Hinglish) — the
   agent should still **understand** mixed input (Groq's Llama models handle this fine)
   even though its own replies stay consistently in the one selected language, so the
   conversation doesn't feel erratic.
3. **STT:** pass `session.language` as the explicit `language` parameter to
   `whisper-large-v3` (Section 5) rather than relying on auto-detect, for the same
   reliability reason as above.
4. **TTS (browser `SpeechSynthesis`):** select a voice whose `lang` matches `hi-IN` when
   `session.language == "hi"`, else `en-IN`/`en-US`. Voice availability varies by
   browser/OS — at startup, call `speechSynthesis.getVoices()`, filter for a `hi-IN`
   voice, and if none is installed on the demo machine, fall back to reading Hindi text
   with whatever default voice is available (it'll mispronounce, but won't crash) and
   flag this as a known limitation, not something to over-engineer for a hackathon.
5. **Knowledge documents:** already bilingual by construction (Section 4) — the
   orchestrator just picks `_en`/`_hi` fields based on `session.language`. `category_id`
   and `subcategory_id` values themselves are never translated; only display text is.
6. **Storage:** save `language` on the `complaints` row. Store the user's **original,
   untranslated transcript** as the record of truth (for the officer/audit trail) —
   only the English-normalized summary (Section 7) is translated, and only for the
   internal embedding step, never shown to the officer as if it were the citizen's own
   words.

## 14. Config (env vars)

```
LLM_PROVIDER=groq
LLM_MODEL=llama-3.3-70b-versatile
GROQ_API_KEY=...
STT_PROVIDER=groq
STT_MODEL=whisper-large-v3         # multilingual, pass language="en"|"hi" per request
EMBEDDING_MODEL=all-MiniLM-L6-v2   # local, no key needed — fine since summaries are
                                    # always normalized to English before embedding
SUPPORTED_LANGUAGES=en,hi
DATABASE_URL=postgresql://...
```

Switching providers later = changing `LLM_PROVIDER`/`LLM_MODEL` and adding a new
`{provider}_provider.py` implementing `LLMProvider` — nothing else in the codebase
should need to change.
