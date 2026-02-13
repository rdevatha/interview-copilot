# PK/SK key builders for the single-table DynamoDB design.
# SESSION-PREP table entities: User, Organization, Plan, Question, Framework, Task
# SESSION-HISTORY table entities: Session, Transcript, Evaluation, CopilotLog, RecordingMeta


# --- SESSION-PREP table ---

# User
def pk_user(user_id: str) -> str:
    return f"USER#{user_id}"


def sk_user_profile() -> str:
    return "PROFILE"


def gsi1pk_email(email: str) -> str:
    return f"EMAIL#{email}"


# Organization
def pk_org(org_id: str) -> str:
    return f"ORG#{org_id}"


def sk_org_meta() -> str:
    return "META"


# Interview Plan
def sk_plan(plan_id: str) -> str:
    return f"PLAN#{plan_id}"


def gsi1pk_user(user_id: str) -> str:
    return f"USER#{user_id}"


# Question
def sk_question(question_id: str) -> str:
    return f"Q#{question_id}"


def gsi1pk_category(category: str) -> str:
    return f"CAT#{category}"


# Framework
def sk_framework(framework_id: str) -> str:
    return f"FW#{framework_id}"


def gsi1pk_type(fw_type: str) -> str:
    return f"TYPE#{fw_type}"


# Task (async tasks like AI generation)
def sk_task(task_id: str) -> str:
    return f"TASK#{task_id}"


# --- SESSION-HISTORY table ---

# Session
def pk_session_org(org_id: str) -> str:
    return f"ORG#{org_id}"


def sk_session(session_id: str) -> str:
    return f"SESS#{session_id}"


def gsi1pk_plan(plan_id: str) -> str:
    return f"PLAN#{plan_id}"


# Transcript segment
def pk_transcript(session_id: str) -> str:
    return f"SESS#{session_id}"


def sk_transcript(timestamp: str) -> str:
    return f"TS#{timestamp}"


# Evaluation
def sk_evaluation(eval_id: str) -> str:
    return f"EVAL#{eval_id}"


# Copilot Log
def sk_copilot_log(timestamp: str) -> str:
    return f"COP#{timestamp}"


# Recording Meta
def sk_recording_meta() -> str:
    return "REC#META"
