# app/services/banner_job.py

from app.services.generate_banner import generate_banner
from app.core.database import SessionLocal
from app.models.campaign import Campaign

def banner_job(campaign_id: int, title: str):
    print(f"🎨 [JOB] Generating banner for campaign {campaign_id}")

    db = SessionLocal()
    try:
        # 1. Generate banner URL (GPT → PNG → R2)
        url = generate_banner(title)

        # 2. Update campaign in DB
        camp = db.query(Campaign).filter(Campaign.id == campaign_id).first()
        if not camp:
            print(f"⚠️ [JOB] Campaign {campaign_id} not found in DB")
            return

        camp.banner_url = url
        db.commit()

        print(f"✅ [JOB] Banner successfully saved for campaign {campaign_id}")
        print(f"🔗 URL: {url}")

    except Exception as e:
        print(f"❌ Banner job failed: {e}")

    finally:
        db.close()