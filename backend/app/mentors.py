"""Mentor assignments. Organisers set them by CSV or per student; each student reads only their own."""
import csv
import io
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, TypeAdapter, ValidationError
from sqlalchemy import text

from . import main

router = APIRouter(prefix="/admin/mentors")
PHONE = re.compile(r"^\+?[0-9][0-9 ()-]{6,19}$")
ROLL = re.compile(r"^[A-Za-z0-9-]{3,32}$")
EMAIL = TypeAdapter(EmailStr)
MAX_ROWS = 5000
FIELDS = "mentor_name name,mentor_email email,mentor_phone phone"


async def lookup(conn, email, roll):
    """A direct email match wins over a roll-number match."""
    row = (await conn.execute(text(f"""SELECT {FIELDS} FROM mentor_assignments
        WHERE student_email=:email OR (:roll IS NOT NULL AND roll_number=:roll)
        ORDER BY student_email IS NULL LIMIT 1"""), dict(email=email, roll=roll or None))).mappings().first()
    return dict(row) if row else None


def mentor(name, email="", phone=""):
    name, email, phone = " ".join(name.split()), email.strip().lower(), " ".join(phone.split())
    if not 2 <= len(name) <= 100:
        raise ValueError("Mentor name needs 2 to 100 characters")
    if email:
        try:
            EMAIL.validate_python(email)
        except ValidationError:
            raise ValueError("Mentor email is not valid") from None
    if phone and not PHONE.fullmatch(phone):
        raise ValueError("Use a phone number such as +91 98765 43210")
    if not (email or phone):
        raise ValueError("Give the mentor's email or phone so the student can reach them")
    return dict(mentor_name=name, mentor_email=email or None, mentor_phone=phone or None)


def parse(raw):
    try:
        return parse_rows(csv.DictReader(io.StringIO(raw.lstrip("\ufeff")), strict=True))
    except csv.Error as exc:
        raise HTTPException(422, f"Invalid CSV: {exc}") from exc


def parse_rows(reader):
    names = [h.strip().lower() for h in reader.fieldnames or []]
    headers = set(names)
    if len(names) != len(headers):
        raise HTTPException(422, "Use each CSV header only once")
    if "mentor_name" not in headers or not headers & {"student_email", "roll_number"}:
        raise HTTPException(422, "Use the header student_email,roll_number,mentor_name,mentor_phone,mentor_email")
    rows, errors, seen = [], [], set()
    for record in reader:
        line = reader.line_num
        if len(rows) + len(errors) >= MAX_ROWS:
            raise HTTPException(422, f"Import at most {MAX_ROWS} students at a time")
        if None in record:
            errors.append({"field": f"line {line}", "message": "More values than column headers"})
            continue
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in record.items() if isinstance(k, str)}
        if not any(r.values()):
            continue
        email, roll = r.get("student_email", "").lower(), r.get("roll_number", "")
        try:
            if not email and not roll:
                raise ValueError("Give the student's email or roll number")
            if email and not main.institute(email):
                raise ValueError("Student email must be an @iiti.ac.in address")
            if email:
                try:
                    EMAIL.validate_python(email)
                except ValidationError:
                    raise ValueError("Student email is not valid") from None
            if roll and not ROLL.fullmatch(roll):
                raise ValueError("Roll number uses 3 to 32 letters, numbers or hyphens")
            keys = {("email", email)} if email else set()
            keys |= {("roll", roll.lower())} if roll else set()
            if keys & seen:
                raise ValueError("This student appears more than once")
            seen |= keys
            rows.append(dict(mentor(r.get("mentor_name", ""), r.get("mentor_email", ""), r.get("mentor_phone", "")),
                             student_email=email or None, roll_number=roll or None))
        except ValueError as exc:
            errors.append({"field": f"line {line}", "message": str(exc)})
    return rows, errors


async def store(c, row, actor):
    await c.execute(text("""DELETE FROM mentor_assignments WHERE (:student_email IS NOT NULL AND student_email=:student_email)
        OR (:roll_number IS NOT NULL AND roll_number=:roll_number)"""), row)
    await c.execute(text("""INSERT INTO mentor_assignments(student_email,roll_number,mentor_name,mentor_email,mentor_phone,updated_by)
        VALUES(:student_email,:roll_number,:mentor_name,:mentor_email,:mentor_phone,:actor)"""), dict(row, actor=actor))


MATCHED = """EXISTS(SELECT 1 FROM users u WHERE u.email=m.student_email OR u.roll_number=m.roll_number)"""


class Import(BaseModel):
    csv: str = Field(min_length=1, max_length=1_000_000)
    replace: bool = False
    reason: str = Field(min_length=10, max_length=500)


@router.post("/import")
async def bulk(body: Import, request: Request, user=Depends(main.identity)):
    rows, errors = parse(body.csv)
    if errors:
        return main.JSONBody({"error": {"code": "VALIDATION", "message": f"{len(errors)} row(s) need fixing. Nothing was imported.",
                                        "details": errors}}, status_code=422)
    if not rows:
        raise HTTPException(422, "The file has no students")
    async with main.db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        before = await c.scalar(text("SELECT count(*) FROM mentor_assignments"))
        if body.replace:
            await c.execute(text("DELETE FROM mentor_assignments"))
        for row in rows:
            await store(c, row, user["email"])
        unmatched = list(await c.scalars(text(f"""SELECT coalesce(student_email,roll_number) FROM mentor_assignments m
            WHERE NOT {MATCHED} ORDER BY 1 LIMIT 50""")))
        from .admin import audit
        await audit(c, user, request, "replace" if body.replace else "import", "mentors", "csv", body.reason,
                    dict(assignments=before), dict(imported=len(rows)))
    return {"imported": len(rows), "unmatched": unmatched}


@router.get("/summary")
async def summary(user=Depends(main.identity)):
    async with main.db.connect() as c:
        row = (await c.execute(text(f"""SELECT (SELECT count(*) FROM mentor_assignments) assigned,
            (SELECT count(*) FROM mentor_assignments m WHERE NOT {MATCHED}) waiting,
            (SELECT count(*) FROM users u WHERE u.status='active' AND u.email NOT IN (SELECT email FROM admins)
              AND u.email!=:owner AND NOT EXISTS(SELECT 1 FROM mentor_assignments m
              WHERE m.student_email=u.email OR m.roll_number=u.roll_number)) without"""),
            dict(owner=main.cfg.owner))).mappings().one()
    return dict(row)


async def student(c, uid):
    row = (await c.execute(text("SELECT uid,email,roll_number FROM users WHERE uid=:uid"), dict(uid=uid))).mappings().first()
    if not row:
        raise HTTPException(404, "Student not found")
    return row


@router.get("/user/{uid}")
async def current(uid: str, user=Depends(main.identity)):
    async with main.db.connect() as c:
        row = await student(c, uid)
        return await lookup(c, row.email, row.roll_number)


class Assignment(BaseModel):
    name: str = Field(max_length=200)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)


@router.put("/user/{uid}")
@router.delete("/user/{uid}")
async def assign(uid: str, request: Request, body: Assignment | None = None, user=Depends(main.identity)):
    async with main.db.begin() as c:
        await c.execute(text("BEGIN IMMEDIATE"))
        row = await student(c, uid)
        before = await lookup(c, row.email, row.roll_number)
        keys = dict(student_email=row.email, roll_number=row.roll_number)
        if request.method == "DELETE":
            await c.execute(text("""DELETE FROM mentor_assignments WHERE student_email=:student_email
                OR (:roll_number IS NOT NULL AND roll_number=:roll_number)"""), keys)
        else:
            try:
                values = mentor(body.name, body.email, body.phone) if body else None
            except ValueError as exc:
                raise HTTPException(422, str(exc))
            if not values:
                raise HTTPException(422, "Enter the mentor details")
            await store(c, dict(values, **keys), user["email"])
        after = await lookup(c, row.email, row.roll_number)
        from .admin import audit
        await audit(c, user, request, "remove" if request.method == "DELETE" else "assign", "mentor", uid,
                    "Mentor assignment updated", before, after)
    return {"mentor": after}
