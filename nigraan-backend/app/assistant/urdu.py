"""The assistant in Urdu — FR-M12-09, NFR-USA-5, B15, O-6.

**Rules, not a model, and the same rules as the English narrator.** Every
sentence below is the Urdu of a sentence `PlainNarrator` writes from the same
payload field, so the two languages say the same things about an incident and
neither knows more. The on-device model writes English only; a reader whose
language is Urdu gets this narrator, and the disclosure says so.

Numbers stay in Western digits, as the console shows them everywhere else, and
names (cameras, zones) are left as the estate wrote them. The text was drafted
for review by a native reader before field use.
"""

from __future__ import annotations

from datetime import datetime

from app.assistant.payloads import BriefingPayload, NarrationPayload

CLASS_UR = {
    "Fighting": "لڑائی",
    "Assault": "حملہ",
    "Robbery": "ڈکیتی",
    "Shooting": "فائرنگ",
    "Intrusion": "بلا اجازت داخلہ",
    "UNCLASSIFIED": "غیر واضح واقعہ",
    "CAMERA_OFFLINE": "کیمرہ بند",
}

PRIORITY_UR = {"CRITICAL": "انتہائی اہم", "HIGH": "اہم", "MEDIUM": "درمیانہ", "LOW": "کم"}

_STATUS_UR = {
    "DETECTED": "کی نشاندہی ہوئی",
    "PENDING_VERIFICATION": "آپریٹر کی تصدیق کا منتظر ہے",
    "VERIFIED": "کی تصدیق ہو گئی",
    "DISPATCHED": "کے لیے گارڈ بھیجا گیا",
    "ACKNOWLEDGED": "گارڈ نے قبول کر لیا",
    "ON_SCENE": "پر گارڈ موقع پر موجود ہے",
    "RESOLVED": "حل ہو گیا",
    "DISMISSED": "مسترد کر دیا گیا",
}

_OUTCOME_UR = {
    "REAL_INCIDENT": "گارڈ نے تصدیق کی کہ واقعہ اصل تھا۔",
    "NOTHING_FOUND": "گارڈ کو وہاں کچھ نہیں ملا۔",
    "ALREADY_RESOLVED": "گارڈ کے پہنچنے سے پہلے معاملہ ختم ہو چکا تھا۔",
}

_HEALTH_UR = {"HEALTHY": "ٹھیک", "DEGRADED": "کمزور", "OFFLINE": "بند"}

_MONTHS_UR = [
    "جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون",
    "جولائی", "اگست", "ستمبر", "اکتوبر", "نومبر", "دسمبر",
]  # fmt: skip


def _when(moment: datetime) -> str:
    return f"{moment.day} {_MONTHS_UR[moment.month - 1]} کو {moment:%H:%M} بجے"


def _class(name: str) -> str:
    return CLASS_UR.get(name, name)


class UrduNarrator:
    """`PlainNarrator`'s sentences, in Urdu."""

    def narrate(self, payload: NarrationPayload) -> str:
        parts: list[str] = []
        where = payload.camera_name
        if payload.zone_name:
            where += f" ({payload.zone_name})"

        if payload.source == "ZONE_RULE":
            basis = "زون کے اصول نے اٹھایا"
        elif payload.source == "PANIC":
            basis = "ایک گارڈ نے پینک بٹن دبا کر اٹھایا"
        elif payload.source == "SYSTEM":
            basis = "سسٹم نے اٹھایا"
        else:
            basis = f"ماڈل نے {payload.confidence:.0%} یقین کے ساتھ پہچانا"

        parts.append(
            f"{where} پر {PRIORITY_UR.get(payload.priority, payload.priority)} ترجیح کا "
            f"{_class(payload.crime_class)} کا واقعہ، جسے {_when(payload.detected_at)} {basis}۔"
        )
        if payload.onset_at and payload.onset_at < payload.detected_at:
            lag = (payload.detected_at - payload.onset_at).total_seconds()
            parts.append(f"واقعہ نشاندہی سے تقریباً {lag:.0f} سیکنڈ پہلے شروع ہوا۔")
        if payload.weapon_signal:
            parts.append("اس کے ساتھ ہتھیار کا اشارہ تھا، جس سے اس کی ترجیح بڑھ گئی۔")
        if payload.auto_verified:
            parts.append("اس کی تصدیق خود بخود ہوئی، کسی انسان کی تصدیق سے پہلے۔")
        parts.append(f"اس واقعے {_STATUS_UR.get(payload.status, payload.status)}۔")
        if payload.unassignable:
            parts.append("اس وقت ڈیوٹی پر کوئی گارڈ موجود نہیں تھا۔")
        if payload.guard_outcome:
            parts.append(_OUTCOME_UR.get(payload.guard_outcome, payload.guard_outcome))
        if payload.dismissal_reason:
            parts.append("اسے ایک مقررہ وجہ سے مسترد کیا گیا۔")
        if payload.timeline:
            first, last = payload.timeline[0], payload.timeline[-1]
            span = (last[0] - first[0]).total_seconds()
            parts.append(
                f"اس کے خلاف {len(payload.timeline)} اندراجات ہیں، جو {span / 60:.0f} منٹ پر پھیلے ہیں۔"
            )
        if payload.trail_summary:
            parts.append(payload.trail_summary)
        parts.append(f"(واقعہ {payload.incident_id})")
        return " ".join(parts)

    def brief(self, payload: BriefingPayload) -> str:
        lines = [
            f"رات کی بریفنگ: {_when(payload.window_start)} سے {_when(payload.window_end)} تک۔",
            "",
        ]
        if payload.total == 0:
            lines.append("رات کو کوئی واقعہ نہیں اٹھا۔")
        else:
            comparison = ""
            if payload.trailing_7day_average:
                average = payload.trailing_7day_average
                ratio = payload.versus_average
                direction = "زیادہ" if ratio > 1 else "کم"
                comparison = f" یہ پچھلے 7 دن کی اوسط {average:.1f} فی رات سے {direction} ہے۔"
            lines.append(f"{payload.total} واقعات اٹھے۔{comparison}")
            if payload.by_priority:
                ordered = sorted(payload.by_priority.items(), key=lambda kv: -kv[1])
                lines.append(
                    "ترجیح کے لحاظ سے: "
                    + "، ".join(f"{count} {PRIORITY_UR.get(name, name)}" for name, count in ordered)
                    + "۔"
                )
            if payload.by_class:
                ordered = sorted(payload.by_class.items(), key=lambda kv: -kv[1])
                lines.append(
                    "قسم کے لحاظ سے: "
                    + "، ".join(f"{count} {_class(name)}" for name, count in ordered)
                    + "۔"
                )
            lines.append(
                f"{payload.dismissed} مسترد اور {payload.resolved} حل ہوئے، "
                f"یعنی مسترد کرنے کی شرح {payload.dismissal_rate:.0%}۔"
            )
        if payload.busiest_camera:
            busiest = f"سب سے مصروف کیمرہ: {payload.busiest_camera}"
            if payload.busiest_zone:
                busiest += f"؛ سب سے مصروف زون: {payload.busiest_zone}"
            lines.append(busiest + "۔")
        if payload.camera_health:
            healthy = payload.camera_health.get("HEALTHY", 0)
            total = sum(payload.camera_health.values())
            trouble = {k: v for k, v in payload.camera_health.items() if k != "HEALTHY"}
            if trouble:
                detail = "، ".join(
                    f"{count} {_HEALTH_UR.get(name, name)}" for name, count in trouble.items()
                )
                lines.append(f"کیمرے: {total} میں سے {healthy} ٹھیک؛ {detail}۔")
            else:
                lines.append(f"کیمرے: تمام {total} ٹھیک۔")
        if payload.unresolved:
            lines.append("")
            lines.append(f"ابھی کھلے ({len(payload.unresolved)}):")
            for incident_id, crime_class, priority, camera in payload.unresolved:
                lines.append(
                    f"  - {camera} پر {PRIORITY_UR.get(priority, priority)} {_class(crime_class)} "
                    f"({str(incident_id)[:8]})"
                )
        return "\n".join(lines)


TEMPLATE_UR = {
    "incident_count": "ایک مدت میں واقعات کی تعداد",
    "incidents_by_class": "قسم کے لحاظ سے واقعات کی تعداد",
    "incidents_by_camera": "ہر کیمرے پر واقعات کی تعداد، سب سے زیادہ پہلے",
    "busiest_hours": "دن کے ہر گھنٹے میں واقعات کی تعداد",
    "dismissal_rate": "اٹھائے گئے واقعات کے مقابلے میں مسترد کیے گئے واقعات",
    "open_incidents": "وہ واقعات جن پر ابھی توجہ درکار ہے، تازہ ترین پہلے",
    "camera_health": "حالت کے لحاظ سے کیمرے",
    "guard_outcomes": "گارڈز کو موقع پر کیا ملا",
}

_PERIOD_UR = {
    "yesterday": "کل",
    "today": "آج",
    "overnight": "رات بھر",
    "the last 7 days": "پچھلے 7 دن",
    "the last 30 days": "پچھلے 30 دن",
    "this month": "اس مہینے",
}


def explain_ur(template_id: str | None, period: str | None, english: str) -> str:
    """The query's explanation in Urdu, or the English when it has no Urdu yet."""
    description = TEMPLATE_UR.get(template_id or "")
    if not description:
        return english
    when = _PERIOD_UR.get(period or "", period or "")
    return f"{description}، {when}۔" if when else f"{description}۔"


__all__ = ["CLASS_UR", "PRIORITY_UR", "TEMPLATE_UR", "UrduNarrator", "explain_ur"]
