from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.models.entities import AuditLog, MinorLearningProgress

LEARNING_MODULES: list[dict[str, Any]] = [
    {
        "slug": "understanding-money",
        "order": 1,
        "title": "Understanding Money",
        "summary": "Learn how income, spending, and digital balances work in everyday life.",
        "reading_minutes": 3,
        "lesson_points": [
            "Money is a limited resource earned through work, allowance, or gifts.",
            "Available balance is what you can spend right now; held balance is temporarily reserved (like pending parental approvals).",
            "Keeping track of small ₹50–₹200 digital payments adds up over a full month.",
        ],
        "key_takeaway": "Every digital rupee in your wallet comes from real value—track inflows and outflows together.",
        "quiz": [
            {
                "id": "q1",
                "question": "If your balance shows ₹1,000 posted and ₹300 held for approval, how much is available to spend right now?",
                "options": ["₹1,300", "₹1,000", "₹700", "₹300"],
                "correct_index": 2,
                "explanation": "Held funds cannot be spent twice—available balance equals posted minus active holds (₹1,000 - ₹300 = ₹700).",
            },
            {
                "id": "q2",
                "question": "Which habit builds strong money awareness earliest?",
                "options": [
                    "Ignoring small UPI spends under ₹100",
                    "Reviewing weekly inflows and outflows",
                    "Spending allowance on day one",
                    "Sharing account balances publicly",
                ],
                "correct_index": 1,
                "explanation": "Small daily purchases add up quickly; weekly reviews keep you in control.",
            },
        ],
    },
    {
        "slug": "needs-vs-wants",
        "order": 2,
        "title": "Needs vs. Wants",
        "summary": "Tell essentials apart from nice-to-have impulses before paying.",
        "reading_minutes": 3,
        "lesson_points": [
            "Needs are essentials required for school, health, and daily basics (textbooks, commute, meals).",
            "Wants are optional upgrades or entertainment (in-game skins, impulse snacks, brand upgrades).",
            "Waiting 24 hours before buying a want reduces impulse regrets.",
        ],
        "key_takeaway": "Cover needs and savings first, then choose wants thoughtfully within what remains.",
        "quiz": [
            {
                "id": "q1",
                "question": "Which item is generally a Need for a student?",
                "options": ["Limited-edition game skin", "School exam textbook", "Impulse bubble tea", "Express fan merch"],
                "correct_index": 1,
                "explanation": "School supplies support education essentials, whereas collectibles and impulse treats are wants.",
            },
            {
                "id": "q2",
                "question": "What does the 24-hour rule help prevent?",
                "options": ["Paying utility bills", "Impulse want purchases", "Saving money", "Checking balances"],
                "correct_index": 1,
                "explanation": "Pausing 24 hours lets excitement settle so you decide intentionally.",
            },
        ],
    },
    {
        "slug": "budgeting-basics",
        "order": 3,
        "title": "Budgeting Basics",
        "summary": "Give every rupee a clear job using simple weekly and monthly limits.",
        "reading_minutes": 4,
        "lesson_points": [
            "A budget is a spending plan created BEFORE money goes out—not a punishment.",
            "A popular starter split is 50% Needs, 30% Wants, and 20% Savings—adjust based on your allowance.",
            "Compare daily limits carefully so you do not run out before the month ends.",
        ],
        "key_takeaway": "Budgeting turns limits into freedom because you know what you can afford guilt-free.",
        "quiz": [
            {
                "id": "q1",
                "question": "If your monthly allowance is ₹2,000 and you save 20%, how much goes to savings?",
                "options": ["₹200", "₹400", "₹500", "₹1,000"],
                "correct_index": 1,
                "explanation": "20% of ₹2,000 = ₹400 set aside before discretionary spending.",
            },
            {
                "id": "q2",
                "question": "When is the best time to set up a category budget?",
                "options": [
                    "After your wallet hits zero",
                    "At the start of the month or allowance cycle",
                    "Only once a year",
                    "Never—just guess",
                ],
                "correct_index": 1,
                "explanation": "Planning before spending keeps you from overshooting early in the cycle.",
            },
        ],
    },
    {
        "slug": "saving-money",
        "order": 4,
        "title": "Saving Money",
        "summary": "Pay yourself first and see how small regular savings grow over time.",
        "reading_minutes": 3,
        "lesson_points": [
            "Pay yourself first: move savings immediately when your allowance arrives.",
            "Saving ₹50 per day builds ₹1,500 in 30 days and over ₹18,000 in a year.",
            "Emergency buffers protect you from unexpected school or bike repair costs.",
        ],
        "key_takeaway": "Consistency beats size—saving a small fixed percentage every cycle compounds fast.",
        "quiz": [
            {
                "id": "q1",
                "question": "What does 'pay yourself first' mean?",
                "options": [
                    "Buy a snack before anything else",
                    "Move your savings share right when you receive money",
                    "Spend leftover coins at month end",
                    "Borrow from friends",
                ],
                "correct_index": 1,
                "explanation": "Saving first guarantees goals happen instead of hoping leftovers remain.",
            },
            {
                "id": "q2",
                "question": "How much do you save in 10 weeks if you put aside ₹150 every week?",
                "options": ["₹750", "₹1,000", "₹1,500", "₹3,000"],
                "correct_index": 2,
                "explanation": "10 weeks × ₹150 = ₹1,500 saved steadily.",
            },
        ],
    },
    {
        "slug": "financial-goals",
        "order": 5,
        "title": "Financial Goals",
        "summary": "Turn big purchases like headphones or laptops into clear monthly milestones.",
        "reading_minutes": 4,
        "lesson_points": [
            "Specific goals need three numbers: target price, target date, and current saved amount.",
            "Required monthly contribution = Remaining amount ÷ Months left.",
            "Splitting a ₹6,000 goal over 6 months takes ₹1,000/month—manageable without stress.",
        ],
        "key_takeaway": "Clear target dates turn wishes into achievable math.",
        "quiz": [
            {
                "id": "q1",
                "question": "You want ₹3,600 headphones in 4 months and have ₹1,200 saved. How much more must you save per month?",
                "options": ["₹400", "₹600", "₹900", "₹1,200"],
                "correct_index": 1,
                "explanation": "Remaining needed is ₹3,600 - ₹1,200 = ₹2,400. Over 4 months that is ₹600/month.",
            },
            {
                "id": "q2",
                "question": "What helps keep multi-month savings goals on track?",
                "options": [
                    "No target date",
                    "Prioritizing 1–2 top goals and tracking progress %",
                    "Changing targets weekly",
                    "Hiding goal totals",
                ],
                "correct_index": 1,
                "explanation": "Focused priorities and clear progress milestones keep motivation strong.",
            },
        ],
    },
    {
        "slug": "responsible-digital-payments",
        "order": 6,
        "title": "Responsible Digital Payments",
        "summary": "Safe UPI PIN habits, verifying merchant VPAs, and respecting approval limits.",
        "reading_minutes": 4,
        "lesson_points": [
            "Your UPI PIN is ONLY for sending money—you NEVER enter a PIN to receive money.",
            "Always verify the merchant name and exact ₹ amount on the payment confirmation screen.",
            "Large purchases above ₹3,000 go to your parent for safe verification instead of rushing.",
        ],
        "key_takeaway": "Verify recipient, check the amount, and keep your UPI PIN strictly private.",
        "quiz": [
            {
                "id": "q1",
                "question": "Do you need to enter your UPI PIN to RECEIVE prize or refund money?",
                "options": [
                    "Yes, always",
                    "Only on weekends",
                    "No—PIN is ONLY required to send/authorize money out",
                    "Only for amounts under ₹500",
                ],
                "correct_index": 2,
                "explanation": "PIN authorization only approves outgoing debits—entering PIN on collect links sends your money away!",
            },
            {
                "id": "q2",
                "question": "Before confirming a UPI QR payment, what should you check?",
                "options": [
                    "Verified merchant display name and exact rupee amount",
                    "Nothing, scan fast",
                    "Only the store poster color",
                    "Turn off notifications",
                ],
                "correct_index": 0,
                "explanation": "Confirming receiver name and exact digits avoids typos and QR swap fraud.",
            },
        ],
    },
    {
        "slug": "recognizing-financial-scams",
        "order": 7,
        "title": "Recognizing Financial Scams",
        "summary": "Spot fake cashback QR codes, urgent OTP traps, and social-engineering scams.",
        "reading_minutes": 4,
        "lesson_points": [
            "Scammers create fake urgency ('claim within 5 mins or account blocked!').",
            "NEVER share a 6-digit OTP, password, or screen-share access with callers claiming to be bank support.",
            "If an offer sounds too good to be true ('win ₹50,000 by paying ₹49 fee'), it is a scam.",
        ],
        "key_takeaway": "Real banks and apps never ask for your OTP, PIN, or advance fees to unlock prizes.",
        "quiz": [
            {
                "id": "q1",
                "question": "A stranger sends a 'Scan QR to receive ₹2,000 cashback' link. What should you do?",
                "options": [
                    "Scan and enter UPI PIN immediately",
                    "Decline and block—QR codes/collect prompts pull money OUT",
                    "Forward it to classmates",
                    "Share your OTP with them",
                ],
                "correct_index": 1,
                "explanation": "Scanning unknown QR codes or approving collect links authorizes an outgoing debit, never a gift.",
            },
            {
                "id": "q2",
                "question": "Someone calls pretending to be customer support asking for your login OTP. What is the safe action?",
                "options": [
                    "Read the 6-digit OTP aloud",
                    "Hang up immediately and tell a trusted guardian",
                    "Send OTP via screenshot",
                    "Install remote screen-share app",
                ],
                "correct_index": 1,
                "explanation": "OTPs unlock account access; legitimate support never asks you for your OTP or screen sharing.",
            },
        ],
    },
    {
        "slug": "understanding-allowances",
        "order": 8,
        "title": "Understanding Allowances",
        "summary": "Plan recurring pocket money across the full week or month without running dry.",
        "reading_minutes": 3,
        "lesson_points": [
            "Divide monthly allowances into 4 weekly envelopes so week 1 doesn't eat week 4.",
            "Parental category and per-transaction rules help build safe long-term financial habits.",
            "High-value purchases require clear communication with your parent guardian.",
        ],
        "key_takeaway": "Pacing allowance across all weeks avoids mid-month shortages.",
        "quiz": [
            {
                "id": "q1",
                "question": "If you get ₹1,600 monthly allowance, what is an even weekly spending ceiling?",
                "options": ["₹200/week", "₹400/week", "₹800/week", "₹1,600/week"],
                "correct_index": 1,
                "explanation": "₹1,600 split across 4 weeks leaves ₹400/week evenly (even better if saving ₹300 first!).",
            },
            {
                "id": "q2",
                "question": "Why are parental approval thresholds (like ₹3,000) used?",
                "options": [
                    "To slow down small ₹50 snacks",
                    "To verify big purchases together and guard against mistakes or scams",
                    "To delete transaction history",
                    "To block all digital payments",
                ],
                "correct_index": 1,
                "explanation": "Routine everyday spends proceed immediately while larger outlays involve a parent safeguard.",
            },
        ],
    },
    {
        "slug": "managing-subscriptions",
        "order": 9,
        "title": "Managing Subscriptions",
        "summary": "Catch quiet monthly auto-renewals before unused trials drain your wallet.",
        "reading_minutes": 3,
        "lesson_points": [
            "Free trials often convert automatically into recurring ₹199–₹499 monthly charges.",
            "Review recurring subscriptions once a month and check if you actually use each app.",
            "Multiple small ₹149 streaming/cloud plans can quietly exceed ₹10,000 per year.",
        ],
        "key_takeaway": "Audit recurring charges regularly—cancel unused trials in the app store before renewal.",
        "quiz": [
            {
                "id": "q1",
                "question": "Three unused apps cost ₹200/month each. How much do they cost over one year?",
                "options": ["₹600", "₹2,400", "₹7,200", "₹1,200"],
                "correct_index": 2,
                "explanation": "3 × ₹200 = ₹600/month × 12 months = ₹7,200/year wasted on unused plans.",
            },
            {
                "id": "q2",
                "question": "What is smartest when starting a 7-day 'free trial'?",
                "options": [
                    "Forget it exists",
                    "Note the renewal date immediately and review before it bills",
                    "Add 5 extra trials",
                    "Share account PIN publicly",
                ],
                "correct_index": 1,
                "explanation": "Tracking renewal dates lets you keep only services delivering real value.",
            },
        ],
    },
    {
        "slug": "responsible-borrowing",
        "order": 10,
        "title": "Responsible Borrowing",
        "summary": "Understand interest, 'Buy Now Pay Later' traps, and why saving beats debt.",
        "reading_minutes": 4,
        "lesson_points": [
            "Borrowed money is NOT free income—you must pay back principal plus interest or late fees.",
            "Buy-Now-Pay-Later (BNPL) splits can tempt overspending beyond real allowance limits.",
            "For gadgets and hobbies, saving first avoids stress and earns respect.",
        ],
        "key_takeaway": "Never borrow for impulse wants; save toward purchases so you stay debt-free.",
        "quiz": [
            {
                "id": "q1",
                "question": "What extra cost often applies when paying borrowed money back late?",
                "options": ["Cashback reward", "Interest and late penalty fees", "Free allowance", "Lower principal"],
                "correct_index": 1,
                "explanation": "Late repayments trigger compounding interest charges and fees that make items far costlier.",
            },
            {
                "id": "q2",
                "question": "Which approach is healthiest for buying non-essential gear?",
                "options": [
                    "Save toward a goal ahead of time",
                    "Use high-fee instant credit without a repayment plan",
                    "Borrow from multiple friends to buy impulsively",
                    "Skip tracking repayments",
                ],
                "correct_index": 0,
                "explanation": "Goal-based saving avoids interest costs and builds lasting financial confidence.",
            },
        ],
    },
]

LEARNING_GLOSSARY: list[dict[str, str]] = [
    {"term": "Available Balance", "definition": "Funds currently free to spend after subtracting pending payment holds."},
    {"term": "Budget", "definition": "A planned spending cap per category or month created before spending happens."},
    {"term": "Needs vs. Wants", "definition": "Essentials needed for daily life & study vs. optional lifestyle upgrades."},
    {"term": "Recurring Subscription", "definition": "An automatic repeating weekly, monthly, or annual charge for a service."},
    {"term": "Interest", "definition": "Extra fee charged on borrowed money—or earned on deposited savings over time."},
    {"term": "UPI PIN / OTP", "definition": "Private verification codes authorizing outgoing payments or logins—never share them."},
]

_MODULES_BY_SLUG = {m["slug"]: m for m in LEARNING_MODULES}


def get_financial_glossary() -> list[dict[str, str]]:
    return LEARNING_GLOSSARY


def _compute_achievements(completed_slugs: set[str], perfect_count: int) -> list[dict[str, Any]]:
    return [
        {
            "id": "first_step",
            "title": "Money Explorer",
            "description": "Completed your first FinSight literacy module.",
            "unlocked": len(completed_slugs) >= 1,
        },
        {
            "id": "scam_shield",
            "title": "Scam Shield Guardian",
            "description": "Mastered Digital Payments and Recognizing Financial Scams.",
            "unlocked": {"responsible-digital-payments", "recognizing-financial-scams"}.issubset(completed_slugs),
        },
        {
            "id": "halfway_hero",
            "title": "5-Module Saver",
            "description": "Completed at least 5 financial literacy modules.",
            "unlocked": len(completed_slugs) >= 5,
        },
        {
            "id": "perfectionist",
            "title": "Quiz Ace",
            "description": "Scored 100% on 3 or more financial quizzes.",
            "unlocked": perfect_count >= 3,
        },
        {
            "id": "finsight_graduate",
            "title": "FinSight Financial Graduate",
            "description": "Completed all 10 interactive financial literacy lessons.",
            "unlocked": len(completed_slugs) == len(LEARNING_MODULES),
        },
    ]


async def get_learning_modules_with_progress(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(MinorLearningProgress).where(
                MinorLearningProgress.workspace_id == workspace_id,
                MinorLearningProgress.user_id == user_id,
            )
        )
    ).scalars().all()
    progress_map = {r.module_slug: r for r in rows}

    completed_slugs: set[str] = set()
    perfect_count = 0
    scored_modules = []
    out_modules: list[dict[str, Any]] = []
    next_suggested: Optional[str] = None

    for mod in LEARNING_MODULES:
        p = progress_map.get(mod["slug"])
        is_completed = bool(p and p.completed)
        if is_completed:
            completed_slugs.add(mod["slug"])
        elif next_suggested is None:
            next_suggested = mod["slug"]
        if p and p.score_pct == 100:
            perfect_count += 1
        if p and p.attempts > 0:
            scored_modules.append(int(p.score_pct))

        # Never leak correct_index before submission unless user wants quiz UI; keep answers clean:
        quiz_public = [
            {"id": q["id"], "question": q["question"], "options": q["options"]}
            for q in mod["quiz"]
        ]
        out_modules.append(
            {
                "slug": mod["slug"],
                "order": mod["order"],
                "title": mod["title"],
                "summary": mod["summary"],
                "reading_minutes": mod["reading_minutes"],
                "lesson_points": mod["lesson_points"],
                "key_takeaway": mod["key_takeaway"],
                "quiz": quiz_public,
                "progress": {
                    "completed": is_completed,
                    "score_pct": int(p.score_pct) if p else 0,
                    "attempts": int(p.attempts) if p else 0,
                    "completed_at": p.completed_at.isoformat() if (p and p.completed_at) else None,
                },
            }
        )

    avg_score = round(sum(scored_modules) / len(scored_modules), 1) if scored_modules else 0.0
    return {
        "workspace_id": workspace_id,
        "summary": {
            "total_modules": len(LEARNING_MODULES),
            "completed_modules": len(completed_slugs),
            "completion_pct": round((len(completed_slugs) / len(LEARNING_MODULES)) * 100, 1),
            "average_score_pct": avg_score,
            "next_recommended_slug": next_suggested,
        },
        "achievements": _compute_achievements(completed_slugs, perfect_count),
        "modules": out_modules,
        "glossary": LEARNING_GLOSSARY,
    }


async def get_learning_summary(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
) -> dict[str, Any]:
    full = await get_learning_modules_with_progress(db, workspace_id=workspace_id, user_id=user_id)
    return {
        "summary": full["summary"],
        "achievements": full["achievements"],
        "next_module": next(
            (m["title"] for m in full["modules"] if m["slug"] == full["summary"]["next_recommended_slug"]),
            "All modules completed!",
        ),
    }


async def evaluate_and_save_quiz(
    db: AsyncSession,
    *,
    workspace_id: str,
    user_id: str,
    module_slug: str,
    answers: list[int],
) -> dict[str, Any]:
    mod = _MODULES_BY_SLUG.get(module_slug)
    if not mod:
        raise ValueError(f"Unknown learning module: {module_slug}")

    quiz = mod["quiz"]
    if len(answers) != len(quiz):
        raise ValueError(f"Expected {len(quiz)} answers for module '{module_slug}', got {len(answers)}.")

    results: list[dict[str, Any]] = []
    correct_count = 0
    for q, selected in zip(quiz, answers):
        is_right = int(selected) == int(q["correct_index"])
        if is_right:
            correct_count += 1
        results.append(
            {
                "question_id": q["id"],
                "selected_index": int(selected),
                "correct_index": int(q["correct_index"]),
                "is_correct": is_right,
                "explanation": q["explanation"],
            }
        )

    total = len(quiz)
    score_pct = int(round((correct_count / total) * 100)) if total > 0 else 0
    passed = score_pct >= 50
    now = datetime.now(timezone.utc)

    existing = (
        await db.execute(
            select(MinorLearningProgress).where(
                MinorLearningProgress.workspace_id == workspace_id,
                MinorLearningProgress.user_id == user_id,
                MinorLearningProgress.module_slug == module_slug,
            )
        )
    ).scalars().first()

    if existing:
        existing.attempts = int(existing.attempts or 0) + 1
        existing.last_answers = answers
        if score_pct >= int(existing.score_pct or 0):
            existing.score_pct = score_pct
            existing.correct_answers = correct_count
            existing.total_questions = total
        if passed and not existing.completed:
            existing.completed = True
            existing.completed_at = now
        existing.updated_at = now
    else:
        db.add(
            MinorLearningProgress(
                workspace_id=workspace_id,
                user_id=user_id,
                module_slug=module_slug,
                completed=passed,
                score_pct=score_pct,
                correct_answers=correct_count,
                total_questions=total,
                attempts=1,
                last_answers=answers,
                completed_at=now if passed else None,
            )
        )

    db.add(
        AuditLog(
            workspace_id=workspace_id,
            user_id=user_id,
            action="minor.learning.quiz_submit",
            entity_type="minor_learning_progress",
            entity_id=module_slug,
            new_values={"score_pct": score_pct, "passed": passed},
        )
    )
    await db.commit()

    refreshed = await get_learning_modules_with_progress(db, workspace_id=workspace_id, user_id=user_id)
    return {
        "module_slug": module_slug,
        "module_title": mod["title"],
        "score_pct": score_pct,
        "correct_answers": correct_count,
        "total_questions": total,
        "passed": passed,
        "question_results": results,
        "summary": refreshed["summary"],
        "achievements": refreshed["achievements"],
    }
