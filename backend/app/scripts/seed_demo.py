"""Pre-load demo complaints so the officer dashboard looks alive (Section 11.9).

Usage:
    python -m app.scripts.seed_demo            # add demo rows (idempotent-ish)
    python -m app.scripts.seed_demo --purge    # wipe ALL complaints first, then seed
    python -m app.scripts.seed_demo --if-empty # seed only when the table is empty

No LLM calls: summaries/pincodes are pre-written, embeddings run locally.
"""
import argparse
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from app.db import SessionLocal
from app.knowledge import loader
from app.models import Complaint
from app.services import duplicate_detector
from app.services.complaint_service import generate_complaint_id
from app.services.embeddings import embed_text
from app.services.priority_engine import compute_base_priority

P = "mg road sector 4"


def _t(*lines: str) -> list[dict]:
    return [{"role": "user", "content": u} for u in lines]


SEED_COMPLAINTS = [
    # Cluster 1: electricity outage pile-up (3 reports, 2 languages)
    {"category": "electricity", "subcategory": "power_outage", "language": "hi", "age": 10,
     "status": "filed", "summary": "Power outage, MG Road Sector 4, Pune", "pincode": P,
     "utterances": ["मेरे इलाके में कल रात से बिजली गुल है", "एमजी रोड सेक्टर 4 पुणे"],
     "collected": {"location": "MG Road Sector 4, Pune", "duration": "कल रात से"}},
    {"category": "electricity", "subcategory": "power_outage", "language": "en", "age": 3,
     "status": "filed", "summary": "Power outage, MG Road Sector 4, Pune", "pincode": P,
     "utterances": ["No electricity in our block since Tuesday night", "MG Road Sector 4"],
     "collected": {"location": "MG Road Sector 4", "duration": "since Tuesday"}},
    {"category": "electricity", "subcategory": "power_outage", "language": "en", "age": 0,
     "status": "filed", "summary": "Power outage, MG Road Sector 4, Pune", "pincode": P,
     "utterances": ["Whole street is dark since this morning, MG Road Sector 4"],
     "collected": {"location": "MG Road Sector 4", "duration": "since morning"}},

    # Cluster 2: banking fraud pile-up (Hinglish keyword "धोखाधड़ी" + summary "fraud")
    {"category": "banking", "subcategory": "card_fraud", "language": "hi", "age": 2,
     "status": "filed", "summary": "ATM card fraud, unauthorized withdrawal", "pincode": "kothrud pune",
     "utterances": ["मेरे कार्ड से धोखाधड़ी हुई है", "25000 रुपये कट गए"],
     "collected": {"bank_name": "SBI", "when_occurred": "पिछले हफ्ते", "amount_involved": "₹25,000"}},
    {"category": "banking", "subcategory": "card_fraud", "language": "en", "age": 1,
     "status": "filed", "summary": "ATM card fraud, unauthorized withdrawal", "pincode": "kothrud pune",
     "utterances": ["Someone withdrew money using my card details"],
     "collected": {"bank_name": "SBI", "when_occurred": "last week", "amount_involved": "25000"}},

    # High-severity single: police, life-threatening
    {"category": "police", "subcategory": "harassment", "language": "en", "age": 1,
     "status": "filed", "summary": "Harassment complaint, threats near Kothrud bus stop", "pincode": "kothrud pune",
     "utterances": ["Someone is threatening my daughter near the bus stop, it is life-threatening"],
     "collected": {"location": "Kothrud bus stop, Pune", "date_time": "yesterday evening"}},

    # Municipal: old + repeated + no response -> rides the time cap
    {"category": "municipal", "subcategory": "garbage", "language": "en", "age": 28,
     "status": "in_progress", "summary": "Garbage not collected, Yerawada ward", "pincode": "yerawada pune",
     "utterances": ["Garbage has not been collected for a month", "We complained repeatedly but no response"],
     "collected": {"location": "Yerawada, Pune", "issue_since": "about a month"}},

    {"category": "municipal", "subcategory": "potholes", "language": "en", "age": 25,
     "status": "filed", "summary": "Pothole damage, FC Road", "pincode": "fc road pune",
     "utterances": ["Huge potholes on FC Road, two-wheeler accidents happening"],
     "collected": {"location": "FC Road, Pune", "issue_since": "3 weeks"}},

    {"category": "pension", "subcategory": "ppo_issues", "language": "en", "age": 7,
     "status": "filed", "summary": "PPO not received after retirement", "pincode": None,
     "utterances": ["My father is elderly and his PPO has not arrived for months"],
     "collected": {"department": "Railways", "issue_since": "4 months"}},

    {"category": "pds", "subcategory": "dealer_overcharging", "language": "hi", "age": 4,
     "status": "filed", "summary": "Ration dealer overcharging for kerosene", "pincode": "hadapsar pune",
     "utterances": ["राशन डीलर बार-बार ज़्यादा पैसे ले रहा है", "हडपसर दुकान"],
     "collected": {"shop_or_area": "Hadapsar ration shop", "issue_since": "2 months"}},

    {"category": "railways", "subcategory": "ticket_refund", "language": "en", "age": 14,
     "status": "filed", "summary": "Ticket refund pending after cancelled train", "pincode": None,
     "utterances": ["Train was cancelled but refund still not credited", "PNR 4527891234"],
     "collected": {"train_and_date": "Pune-Mumbai Express, 30 Aug", "pnr_number": "4527891234"}},

    {"category": "income_tax", "subcategory": "refund_delay", "language": "en", "age": 20,
     "status": "filed", "summary": "Income tax refund delay for AY 2024-25", "pincode": None,
     "utterances": ["Refund not received even after 8 months of filing"],
     "collected": {"assessment_year": "2024-25", "issue_since": "8 months"}},

    {"category": "passport", "subcategory": "police_verification", "language": "en", "age": 6,
     "status": "in_progress", "summary": "Passport police verification stuck", "pincode": None,
     "utterances": ["Police verification pending for two months at PSK Mumbai"],
     "collected": {"passport_office": "PSK Mumbai", "applied_on": "June 2026"}},

    {"category": "electricity", "subcategory": "billing_error", "language": "en", "age": 18,
     "status": "resolved", "summary": "Electricity bill charged twice", "pincode": "kothrud pune",
     "utterances": ["My electricity bill was charged twice this month"],
     "collected": {"location": "Kothrud", "duration": "this month"}},

    {"category": "labour", "subcategory": "wages_unpaid", "language": "hi", "age": 2,
     "status": "filed", "summary": "Construction site wages unpaid for 2 months", "pincode": None,
     "utterances": ["ठेकेदार ने दो महीने की मजदूरी नहीं दी", "बार-बार माँगने पर भी नहीं मिली"],
     "collected": {"employer": "Shree Builders", "workplace_location": "Wagholi site", "issue_since": "2 months"}},
]


def purge_complaints() -> None:
    with SessionLocal() as db:
        db.execute(sa_delete(Complaint))
        db.commit()


def seed(reset: bool = False, make_id=None) -> list[str]:
    if reset:
        purge_complaints()
    created: list[str] = []
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        for entry in SEED_COMPLAINTS:
            dept = loader.get_department(entry["category"])

            def exists(cid: str) -> bool:
                return db.execute(
                    select(Complaint.complaint_id).where(Complaint.complaint_id == cid)
                ).scalar() is not None

            complaint = Complaint(
                complaint_id=(make_id(db) if make_id else generate_complaint_id(exists)),
                category_id=entry["category"],
                subcategory_id=entry["subcategory"],
                department=dept["department"],
                sla_days=dept["sla_days"],
                language=entry["language"],
                transcript=_t(*entry["utterances"]),
                raw_text=" ".join(entry["utterances"]),
                collected_fields=entry["collected"],
                english_summary=entry["summary"],
                pincode_or_area=entry["pincode"],
                status=entry["status"],
                created_at=now - timedelta(days=entry["age"]),
                updated_at=now - timedelta(days=entry["age"]),
            )
            complaint.embedding = embed_text(entry["summary"])
            if entry["pincode"]:
                match, _dist = duplicate_detector.find_primary_for(
                    db, entry["category"], complaint.embedding, entry["pincode"]
                )
                if match is not None:
                    duplicate_detector.link_to_primary(db, complaint, match)
            complaint.base_priority = compute_base_priority(complaint)
            db.add(complaint)
            db.commit()  # commit per entry: with autoflush off, later entries must see earlier ones
            created.append(complaint.complaint_id)
    return created


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed demo complaints")
    parser.add_argument("--purge", action="store_true", help="delete ALL complaints before seeding")
    parser.add_argument("--if-empty", action="store_true", help="skip seeding when complaints already exist")
    args = parser.parse_args()

    if args.if_empty:
        with SessionLocal() as db:
            if db.query(Complaint).count() > 0:
                print("complaints already present; skipping seed")
                raise SystemExit(0)

    ids = seed(reset=args.purge)
    print(f"seeded {len(ids)} complaints")
    for cid in ids:
        print(" ", cid)
