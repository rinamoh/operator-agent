"""Tools and context parts that exist in code. Registry entries may only choose from these."""

LEVELS = ("act", "act_and_tell", "wait")  # from most freedom to least

# The least strict level each tool may have. An entry can be stricter, never looser.
TOOL_MINIMUM_LEVEL = {
    "assign_task": "act",
    "write_forecast": "act",
    "write_report": "act_and_tell",
    "ask_owner": "wait",
    "directory_search": "act",
    "read_profiles": "act",
    "write_prospect_file": "act",
    "claim_lookup": "act",
    "draft_message": "act",
    "send_message": "act_and_tell",
    "schedule_followup": "act",
    "classify_reply": "act",
    "answer": "act_and_tell",
    "book_call": "act_and_tell",
    "record_opt_out": "act",
    "record_promise": "act",
    "keep_promise": "act",
    "handoff_to_owner": "act_and_tell",
    "quote_price": "wait",
    "offer_discount": "wait",
    "submit_order": "wait",
    "order_status": "act",
    "update_customer": "act_and_tell",
}

# Opting out must take effect at once, so no entry may make it wait.
MUST_BE_IMMEDIATE = {"record_opt_out"}

# Tools that send words or commitments to a prospect.
PROSPECT_TOOLS = {
    "draft_message", "send_message", "answer", "book_call",
    "quote_price", "offer_discount", "update_customer",
}

CONTEXT_PARTS = {
    "goal", "pipeline_counts", "open_approvals", "last_forecast",
    "product_fit", "directory_results", "prospect_file", "prospect_thread",
    "open_commitments", "product_entry", "approved_templates",
    "pilot_terms", "order_status", "owner_rules",
}

# Everything that can wake an agent.
WAKE_EVENTS = {
    "heartbeat", "stage_change", "owner_decision", "task", "followup_due",
    "reply", "pilot_approved", "order_status",
}

# Context parts that contain text written by a prospect.
PROSPECT_TEXT_PARTS = {"prospect_thread"}


def is_looser(level: str, minimum: str) -> bool:
    return LEVELS.index(level) < LEVELS.index(minimum)
