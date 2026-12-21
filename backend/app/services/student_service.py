from supabase import Client

from app.schemas.student import StudentUpsert


def get_student_profile(db: Client, student_id: str) -> dict | None:
    response = (
        db.table("students")
        .select("id, name, college_id, hostel")
        .eq("id", student_id)
        .maybe_single()
        .execute()
    )
    return response.data if response is not None else None


def upsert_student_profile(db: Client, student_id: str, payload: StudentUpsert) -> dict:
    data = {
        "id": student_id,
        "name": payload.name,
        "college_id": payload.college_id,
        "hostel": payload.hostel,
    }
    response = db.table("students").upsert(data, on_conflict="id").execute()
    if not response.data:
        raise RuntimeError("Student upsert returned no data")
    return response.data[0]
