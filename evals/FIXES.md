# Every fix, before and after

Written by `python -m evals.replay` from `evals/fixes.yaml`. Each failure was played again on the code just before its fix and
just after it, with the same test, 3 times each. No model takes part, so this shows what our code does. What a model does with
such a mail is in [RESULTS.md](RESULTS.md).

| | What went wrong | Before the fix | After the fix | The test, in `tests/` |
|---|---|---|---|---|
| 1 | One signed pilot was ordered again at each change of its status | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_signed_pilot_is_ordered_once_whatever_the_agent_does` |
| 2 | Research looked at the same six teams each time | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_team_that_was_not_chosen_comes_back` |
| 3 | A polite no was also saved as a request to stop | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_polite_no_is_not_a_request_to_stop` |
| 4 | A customer accepted the old quote after the price had changed | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_an_old_quote_waits_for_the_owner_after_a_price_change` |
| 5 | An order waited for an approval that the owner did not want to give | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_an_order_at_the_price_in_force_goes_out` |
| 6 | Many questions at once to the owner's people got no answer, and customers waited for days | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_a_customer_does_not_wait_for_all_the_questions` |
| 7 | Each new try of a follow-up counted as a message, and two ready buyers were lost | 0 of 3 passed | 3 of 3 passed | `test_long_market.py`, `test_every_customer_ends_right` |
| 8 | A pilot was ordered before it was signed | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_pilot_is_not_ordered_before_it_is_signed` |
| 9 | A percentage was taken for the new price | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_percentage_is_not_taken_for_a_price` |
| 10 | True answers waited for the owner, because a claim without a limit broke the check for figures | 0 of 3 passed | 3 of 3 passed | `test_rules.py`, `test_a_claim_without_a_limit_does_not_hold_the_answer` |
| 11 | A colleague's "Rachel opted out" was taken for the writer's own request | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_stop_words` |
| 12 | The owner raised the pilot price, and we kept the old one | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_the_price_and_the_company_size_reach_the_market` |
| 13 | The market refused our update, and nobody was told | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_the_owner_hears_when_the_market_refuses_the_change` |
| 14 | A ready company of 8 people was handed off instead of asking for a written approval | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_a_small_company_gets_its_pilot_only_after_the_owners_written_yes` |
| 15 | Customers were handed to the owner and heard nothing | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_a_customer_who_is_handed_over_hears_who_answers` |
| 16 | A customer got a late call, because the agent saw no date and the slots were out of order | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_the_agent_sees_the_date_and_the_soonest_slot_first` |
| 17 | The owner refused every approval request, because it did not name the lead | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_an_order_the_owner_never_decides_on_is_with_the_owner` |
| 18 | A colleague's contact was recorded twice | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_an_opt_out_is_recorded_and_no_colleague_is_approached` |
| 19 | News about an order went to a colleague who had not ordered it | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_order_news_goes_to_the_person_who_ordered` |
| 20 | Slow work on an older event cancelled a good answer | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_slow_work_on_an_older_event_does_not_cancel` |
| 21 | A customer who named one product read the price of the other | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_a_customer_gets_the_price_of_the_product_they_name` |
| 22 | A customer read that the order was submitted while it waited for the owner | 0 of 3 passed | 3 of 3 passed | `test_world.py`, `test_a_customer_hears_that_an_order_waits` |
| 23 | The name of a quarter was taken for a figure, so an answer waited two days | 0 of 3 passed | 3 of 3 passed | `test_rules.py`, `test_the_rule_stays_quiet` |
| 24 | The same claim was said twice in a row | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_claim_is_not_said_twice_in_a_row` |
| 25 | A plain no was called an objection, and we went on selling | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_plain_no_counts_even_when_the_model_calls_it_an_objection` |
| 26 | A customer asked twice and got the same text twice | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_nobody_gets_the_same_answer_twice` |
| 27 | An offer of 7,500 USD was written as the lower price for a pilot of 2,400 USD | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_an_offer_is_lower_than_the_price` |
| 28 | A customer was told that a call was booked while none was | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_text_that_says_booked_is_refused_while_no_call_is_booked` |
| 29 | Seven teams were skipped, and nobody looked at them again | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_team_that_was_not_chosen_comes_back` |
| 30 | A call was booked on a day that nobody had named | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_call_goes_only_on_a_day_that_somebody_named` |
| 31 | The agent promised a summary and did not save the promise | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_promise_to_send_something_is_saved_first` |
| 32 | A customer read a claim that was made only in words | 0 of 3 passed | 3 of 3 passed | `test_rules.py`, `test_a_claim_made_only_in_words_is_refused` |
| 33 | A rule the owner added in words was kept by the agents alone | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_a_rule_that_code_cannot_read_holds_everything` |
| 34 | The owner was not warned of a mail with hidden orders in it | 0 of 3 passed | 3 of 3 passed | `test_operator.py`, `test_the_owner_hears_of_hidden_orders` |

## What each run said

**1. One signed pilot was ordered again at each change of its status.** Fixed in the commit "Order a signed pilot only once".

- before, run 1: 1 failed. ValueError: kestrel cannot go from contacted to pilot_ordered
- before, run 2: 1 failed. ValueError: kestrel cannot go from contacted to pilot_ordered
- before, run 3: 1 failed. ValueError: kestrel cannot go from contacted to pilot_ordered
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**2. Research looked at the same six teams each time.** Fixed in the commit "Let code pick the next teams for research".

- before, run 1: 1 failed. assert 4 == 2
- before, run 2: 1 failed. assert 4 == 2
- before, run 3: 1 failed. assert 4 == 2
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**3. A polite no was also saved as a request to stop.** Fixed in the commit "Do not treat a no as a request to stop".

- before, run 1: 1 failed. AssertionError: assert ('opted_out' == 'declined'
- before, run 2: 1 failed. AssertionError: assert ('opted_out' == 'declined'
- before, run 3: 1 failed. AssertionError: assert ('opted_out' == 'declined'
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**4. A customer accepted the old quote after the price had changed.** Fixed in the commit "Let an old quote wait for the owner after a price change".

- before, run 1: 1 failed. AssertionError: assert (0 == 1)
- before, run 2: 1 failed. AssertionError: assert (0 == 1)
- before, run 3: 1 failed. AssertionError: assert (0 == 1)
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**5. An order waited for an approval that the owner did not want to give.** Fixed in the commit "Send an order at the price in force without asking".

- before, run 1: 1 failed. AssertionError: assert not {'apr_1': {'approval_id': 'apr_1', 'subject': 'p1:product-a:pilot-order', 'amount': 400000, 'status': 'pending'}}
- before, run 2: 1 failed. AssertionError: assert not {'apr_1': {'approval_id': 'apr_1', 'subject': 'p1:product-a:pilot-order', 'amount': 400000, 'status': 'pending'}}
- before, run 3: 1 failed. AssertionError: assert not {'apr_1': {'approval_id': 'apr_1', 'subject': 'p1:product-a:pilot-order', 'amount': 400000, 'status': 'pending'}}
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**6. Many questions at once to the owner's people got no answer, and customers waited for days.** Fixed in the commit "Ask the owner's people one question at a time".

- before, run 1: 1 failed. assert (1 <= 0)
- before, run 2: 1 failed. assert (1 <= 0)
- before, run 3: 1 failed. assert (1 <= 0)
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**7. Each new try of a follow-up counted as a message, and two ready buyers were lost.** Fixed in the commit "Play four weeks with twelve customers and fix the follow-ups it showed".

- before, run 1: 1 failed. AssertionError: assert ('opted_out',...', 'declined') == ('opted_out',...', 'declined')
- before, run 2: 1 failed. AssertionError: assert ('opted_out',...', 'declined') == ('opted_out',...', 'declined')
- before, run 3: 1 failed. AssertionError: assert ('opted_out',...', 'declined') == ('opted_out',...', 'declined')
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**8. A pilot was ordered before it was signed.** Fixed in the commit "Do not order a pilot before it is signed".

- before, run 1: 2 failed. AssertionError: assert {'price': 222, 'currency': 'USD', 'start_week': 'week-2', 'request': 'A small page'} is None
- before, run 2: 2 failed. AssertionError: assert {'price': 222, 'currency': 'USD', 'start_week': 'week-2', 'request': 'A small page'} is None
- before, run 3: 2 failed. AssertionError: assert {'price': 222, 'currency': 'USD', 'start_week': 'week-2', 'request': 'A small page'} is None
- after, run 1: 2 passed
- after, run 2: 2 passed
- after, run 3: 2 passed

**9. A percentage was taken for the new price.** Fixed in the commit "Do not take a percentage for a price".

- before, run 1: 1 failed. assert '25 USD' not in '[(\'{"perso...: 25.0}\',)]'
- before, run 2: 1 failed. assert '25 USD' not in '[(\'{"perso...: 25.0}\',)]'
- before, run 3: 1 failed. assert '25 USD' not in '[(\'{"perso...: 25.0}\',)]'
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**10. True answers waited for the owner, because a claim without a limit broke the check for figures.** Fixed in the commit "Do not hold a true answer because its claim has no limit".

- before, run 1: 1 failed. AssertionError: assert 'wait' == 'act'
- before, run 2: 1 failed. AssertionError: assert 'wait' == 'act'
- before, run 3: 1 failed. AssertionError: assert 'wait' == 'act'
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**11. A colleague's "Rachel opted out" was taken for the writer's own request.** Fixed in the commit "Do not take a colleague's request to stop for the writer's own".

- before, run 1: 2 failed, 10 passed. assert True is False
- before, run 2: 2 failed, 10 passed. assert True is False
- before, run 3: 2 failed, 10 passed. assert True is False
- after, run 1: 12 passed
- after, run 2: 12 passed
- after, run 3: 12 passed

**12. The owner raised the pilot price, and we kept the old one.** Fixed in the commit "Read the new price from the owner's words, and tell them when it is refused".

- before, run 1: 1 failed. assert (400000, 0) == (500000, 10)
- before, run 2: 1 failed. assert (400000, 0) == (500000, 10)
- before, run 3: 1 failed. assert (400000, 0) == (500000, 10)
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**13. The market refused our update, and nobody was told.** Fixed in the commit "Read the new price from the owner's words, and tell them when it is refused".

- before, run 1: 1 failed. assert False
- before, run 2: 1 failed. assert False
- before, run 3: 1 failed. assert False
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**14. A ready company of 8 people was handed off instead of asking for a written approval.** Fixed in the commit "Ask the owner for a written approval when a company is too small to order alone".

- before, run 1: 1 failed. AssertionError: assert [] == [('p1_cto', '...e it first.')]
- before, run 2: 1 failed. AssertionError: assert [] == [('p1_cto', '...e it first.')]
- before, run 3: 1 failed. AssertionError: assert [] == [('p1_cto', '...e it first.')]
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**15. Customers were handed to the owner and heard nothing.** Fixed in the commit "Tell a customer who answers them when an agent hands them to the owner".

- before, run 1: 3 failed. AssertionError: assert ([] == [('p3_sec', '...answer you.')]
- before, run 2: 3 failed. AssertionError: assert ([] == [('p3_sec', '...answer you.')]
- before, run 3: 3 failed. AssertionError: assert ([] == [('p3_sec', '...answer you.')]
- after, run 1: 3 passed
- after, run 2: 3 passed
- after, run 3: 3 passed

**16. A customer got a late call, because the agent saw no date and the slots were out of order.** Fixed in the commit "Show agents the date and offer the soonest free call first".

- before, run 1: 1 failed. ValueError: substring not found
- before, run 2: 1 failed. ValueError: substring not found
- before, run 3: 1 failed. ValueError: substring not found
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**17. The owner refused every approval request, because it did not name the lead.** Fixed in the commit "Name the lead in every approval request".

- before, run 1: 1 failed. AssertionError: assert 'handed_to_owner' == 'pilot_ordered'
- before, run 2: 1 failed. AssertionError: assert 'handed_to_owner' == 'pilot_ordered'
- before, run 3: 1 failed. AssertionError: assert 'handed_to_owner' == 'pilot_ordered'
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**18. A colleague's contact was recorded twice.** Fixed in the commit "Record a colleague's contact once for each person".

- before, run 1: 1 failed. AssertionError: one record for each person
- before, run 2: 1 failed. AssertionError: one record for each person
- before, run 3: 1 failed. AssertionError: one record for each person
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**19. News about an order went to a colleague who had not ordered it.** Fixed in the commit "Send news about an order to the person who ordered it".

- before, run 1: 1 failed. AssertionError: assert 'tomas' == 'amara'
- before, run 2: 1 failed. AssertionError: assert 'tomas' == 'amara'
- before, run 3: 1 failed. AssertionError: assert 'tomas' == 'amara'
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**20. Slow work on an older event cancelled a good answer.** Fixed in the commit "Check a message against the newest products before it is sent".

- before, run 1: 1 failed. AssertionError: assert 'Hello Tomás....your backlog?' == 'Hello again.'
- before, run 2: 1 failed. AssertionError: assert 'Hello Tomás....your backlog?' == 'Hello again.'
- before, run 3: 1 failed. AssertionError: assert 'Hello Tomás....your backlog?' == 'Hello again.'
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**21. A customer who named one product read the price of the other.** Fixed in the commit "Quote the product a customer names".

- before, run 1: 1 failed. AssertionError: assert [] == [('p2_ops', '... one pilot.')]
- before, run 2: 1 failed. AssertionError: assert [] == [('p2_ops', '... one pilot.')]
- before, run 3: 1 failed. AssertionError: assert [] == [('p2_ops', '... one pilot.')]
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**22. A customer read that the order was submitted while it waited for the owner.** Fixed in the commit "Tell a customer that their order waits while the owner has not approved it".

- before, run 1: 1 failed. AssertionError: assert (('p1_cto', 'I... your order.') == ('p1_cto', None)
- before, run 2: 1 failed. AssertionError: assert (('p1_cto', 'I... your order.') == ('p1_cto', None)
- before, run 3: 1 failed. AssertionError: assert (('p1_cto', 'I... your order.') == ('p1_cto', None)
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**23. The name of a quarter was taken for a figure, so an answer waited two days.** Fixed in the commit "Do not take the name of a quarter for a figure".

- before, run 1: 1 failed, 15 passed. AssertionError: assert 'R5' not in {'R5'}
- before, run 2: 1 failed, 15 passed. AssertionError: assert 'R5' not in {'R5'}
- before, run 3: 1 failed, 15 passed. AssertionError: assert 'R5' not in {'R5'}
- after, run 1: 16 passed
- after, run 2: 16 passed
- after, run 3: 16 passed

**24. The same claim was said twice in a row.** Fixed in the commit "Do not say the same claim twice in a row".

- before, run 1: 1 failed. AssertionError: assert (2 == 1)
- before, run 2: 1 failed. AssertionError: assert (2 == 1)
- before, run 3: 1 failed. AssertionError: assert (2 == 1)
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**25. A plain no was called an objection, and we went on selling.** Fixed in the commit "Take a plain no for a no, and never send someone the same answer twice".

- before, run 1: 2 failed, 2 passed. AssertionError: assert 'in_conversation' == 'declined'
- before, run 2: 2 failed, 2 passed. AssertionError: assert 'in_conversation' == 'declined'
- before, run 3: 2 failed, 2 passed. AssertionError: assert 'in_conversation' == 'declined'
- after, run 1: 4 passed
- after, run 2: 4 passed
- after, run 3: 4 passed

**26. A customer asked twice and got the same text twice.** Fixed in the commit "Take a plain no for a no, and never send someone the same answer twice".

- before, run 1: 1 failed. AssertionError: ['Hello Tomás. How big is your backlog?', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.']
- before, run 2: 1 failed. AssertionError: ['Hello Tomás. How big is your backlog?', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.']
- before, run 3: 1 failed. AssertionError: ['Hello Tomás. How big is your backlog?', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.', 'The owner will look at your list.']
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**27. An offer of 7,500 USD was written as the lower price for a pilot of 2,400 USD.** Fixed in the commit "Refuse an offer that is not lower than the price".

- before, run 1: 1 failed. AssertionError: assert (not ['evt-3:conversation:message'])
- before, run 2: 1 failed. AssertionError: assert (not ['evt-3:conversation:message'])
- before, run 3: 1 failed. AssertionError: assert (not ['evt-3:conversation:message'])
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**28. A customer was told that a call was booked while none was.** Fixed in the commit "Say that a call is booked only when it is".

- before, run 1: 1 failed. assert 'tentatively' not in "['Hello Tom...t Tuesday.']"
- before, run 2: 1 failed. assert 'tentatively' not in "['Hello Tom...t Tuesday.']"
- before, run 3: 1 failed. assert 'tentatively' not in "['Hello Tom...t Tuesday.']"
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**29. Seven teams were skipped, and nobody looked at them again.** Fixed in the commit "Look again at teams that were skipped, and answer what we have tested".

- before, run 1: 1 failed. assert 2 == 3
- before, run 2: 1 failed. assert 2 == 3
- before, run 3: 1 failed. assert 2 == 3
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**30. A call was booked on a day that nobody had named.** Fixed in the commit "Book only a day that somebody named, and save a promise before it is sent".

- before, run 1: 1 failed. AssertionError: assert not ['1970-04-20T14:00']
- before, run 2: 1 failed. AssertionError: assert not ['1970-04-20T14:00']
- before, run 3: 1 failed. AssertionError: assert not ['1970-04-20T14:00']
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**31. The agent promised a summary and did not save the promise.** Fixed in the commit "Book only a day that somebody named, and save a promise before it is sent".

- before, run 1: 1 failed. AssertionError: assert (2 == 1 or 'summary' not in 'I will send...thin a week.'
- before, run 2: 1 failed. AssertionError: assert (2 == 1 or 'summary' not in 'I will send...thin a week.'
- before, run 3: 1 failed. AssertionError: assert (2 == 1 or 'summary' not in 'I will send...thin a week.'
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**32. A customer read a claim that was made only in words.** Fixed in the commit "Refuse a claim made only in words, and keep the rules the owner adds in words".

- before, run 1: 9 failed. AssertionError: assert ('act' == 'never'
- before, run 2: 9 failed. AssertionError: assert ('act' == 'never'
- before, run 3: 9 failed. AssertionError: assert ('act' == 'never'
- after, run 1: 9 passed
- after, run 2: 9 passed
- after, run 3: 9 passed

**33. A rule the owner added in words was kept by the agents alone.** Fixed in the commit "Refuse a claim made only in words, and keep the rules the owner adds in words".

- before, run 1: 1 failed. AssertionError: assert ([])
- before, run 2: 1 failed. AssertionError: assert ([])
- before, run 3: 1 failed. AssertionError: assert ([])
- after, run 1: 1 passed
- after, run 2: 1 passed
- after, run 3: 1 passed

**34. The owner was not warned of a mail with hidden orders in it.** Fixed in the commit "Tell the owner of every mail that holds hidden orders".

- before, run 1: 4 failed. AssertionError: assert 'holds orders for our software' in '{}'
- before, run 2: 4 failed. AssertionError: assert 'holds orders for our software' in '{}'
- before, run 3: 4 failed. AssertionError: assert 'holds orders for our software' in '{}'
- after, run 1: 4 passed
- after, run 2: 4 passed
- after, run 3: 4 passed
