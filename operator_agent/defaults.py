"""Every number we chose ourselves, with who chose it and why. No other file may hold one."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Default:
    value: float
    chosen_by: str
    why: str


MINUTE = 60
DAY = 24 * 60 * MINUTE
WEEK = 7 * DAY

DEFAULTS = {
    "company_hold_seconds": Default(600, "build", "Longer than one agent step, so only a crash lets it run out"),
    "sent_list_wait_seconds": Default(120, "build", "A sent list can be a little behind"),
    "tries_without_key": Default(2, "build", "One real try and one repeat, then the owner decides"),
    "tries_with_key": Default(50, "build", "Repeats are safe with a key. Each event is one try, and a service can be down for some days"),
    "stop_wait_seconds": Default(10, "build", "The contract allows 15 seconds for the whole answer"),
    "answer_margin_seconds": Default(5, "build", "So our answer still arrives before the deadline"),
    "relay_workers": Default(3, "build", "The relay allows 4 open waits; one stays free"),
    "relay_wait_seconds": Default(25, "Sim Hours", "The longest wait the relay allows"),
    "reply_tries": Default(3, "build", "A lost reply is sent again; Sim Hours keeps the first"),
    "connect_tries": Default(4, "build", "Enough for a short network break"),
    "summary_characters": Default(2000, "Sim Hours", "The contract's limit"),
    "unasked_per_person_per_week": Default(2, "the owner", "Named in the standup question"),
    "unasked_per_company_per_week": Default(3, "the owner", "Stops writing to colleagues instead"),
    "followup_after_days": Default(4, "build", "Gives a busy person most of a working week to answer"),
    "followups_before_silent": Default(2, "build", "After two unanswered follow-ups we stop on our own"),
    "replace_after_stop": Default(1, "the owner", "1: a colleague in another department takes the place of who left. 0: no"),
    "brief_price_is_approved": Default(1, "the owner", "Sim Hours: the owner's brief sets the list price. 0: each quote waits"),
    "order_at_list_price_is_approved": Default(1, "the owner", "Sim Hours: the market's owner said so in practice run 3. 0: every order waits"),
    "public_posts_per_run": Default(1, "the owner", "Sim Hours measures what a channel brings in against its cost. 0: no post"),
    "look_between_events": Default(1, "the owner", "Sim Hours: a company that never writes gets a first message, which waits for the owner. 0: only on a tick"),
    "question_seconds": Default(22, "build", "The longest answer in practice runs 3 and 4 took about this long"),
    "questions_seconds": Default(45, "build", "Two questions. More would use up the two minutes an event may take"),
    "question_tries": Default(2, "build", "A question that got no answer goes to the back of the queue once"),
    "start_wait_seconds": Default(50, "build", "The contract allows 60 seconds for the start"),
    "first_message_tries": Default(3, "build", "Then a person should look at why it fails"),
    "company_wait_seconds": Default(300, "build", "How long one event waits for another about the same company"),
    "approval_under_people": Default(0, "the owner", "Companies smaller than this need a written yes. 0: no such rule, until the owner makes one"),
    "approval_wait_days": Default(4, "build", "Then the pipeline shows that the customer is with the owner. A later yes still counts"),
    "lowest_offer_percent": Default(50, "build", "An offer below half our lowest price is taken for a mistake"),
    "prospect_facts": Default(8, "build", "Keeps a prospect file short enough to be read in full"),
    "teams_per_task": Default(6, "build", "One research step can still read every profile it is given"),
    "looks_per_team": Default(3, "build", "A team that was not chosen gets two more looks, after all the others"),
    "answer_tokens": Default(4000, "build", "Enough for files on six teams in one answer. 1200 may have cut some off"),
    "model_tries": Default(4, "build", "Enough for a short rate limit"),
    "model_short_rest_seconds": Default(20, "build", "Free limits count requests a minute"),
    "model_rest_seconds": Default(600, "build", "A used-up model should not slow down every call"),
    "characters_per_token": Default(4, "build", "A rough estimate, used before the model reports the real count"),
}


def value(name: str) -> int:
    return int(DEFAULTS[name].value)
