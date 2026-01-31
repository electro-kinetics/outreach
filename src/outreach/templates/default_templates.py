"""Default email templates for campaigns."""

# These templates are used as fallbacks and examples.
# The AI engine will personalize these or generate entirely new messages.

INITIAL_OUTREACH_TEMPLATES = [
    {
        "name": "value_focused",
        "subject": "Quick thought about {{company_name}}",
        "body": """Hi {{first_name}},

I noticed {{company_name}} is in the {{industry}} space and thought you might find this relevant.

We help companies like yours {{value_proposition}}.

If you're curious, you can sign up here to explore: {{signup_link}}

Happy to answer any questions.

Best,
{{sender_name}}""",
    },
    {
        "name": "pain_point",
        "subject": "Solving {{pain_point}} at {{company_name}}",
        "body": """Hi {{first_name}},

Many {{title}}s I talk to mention {{pain_point}} as a major challenge.

We've helped similar companies address this - {{proof_point}}.

Worth a look? {{signup_link}}

{{sender_name}}""",
    },
    {
        "name": "casual_intro",
        "subject": "{{first_name}} - quick question",
        "body": """Hi {{first_name}},

I came across {{company_name}} and was impressed by {{personalized_observation}}.

We work with companies in {{industry}} to {{value_proposition}}.

If this sounds interesting, feel free to check us out: {{signup_link}}

Cheers,
{{sender_name}}""",
    },
]

FOLLOWUP_TEMPLATES = [
    {
        "name": "followup_1",
        "subject": "Re: {{original_subject}}",
        "body": """Hi {{first_name}},

Wanted to circle back on my previous note.

{{new_value_add}}

Here's that link again if useful: {{signup_link}}

{{sender_name}}""",
    },
    {
        "name": "followup_2",
        "subject": "Re: {{original_subject}}",
        "body": """{{first_name}},

One more thought - {{relevant_insight}}.

Let me know if you'd like to explore this further.

{{sender_name}}""",
    },
    {
        "name": "final_followup",
        "subject": "Re: {{original_subject}}",
        "body": """Hi {{first_name}},

I'll keep this short - just wanted to give you one last nudge in case timing is better now.

{{signup_link}}

No worries if not a fit. Happy to reconnect down the road.

{{sender_name}}""",
    },
]

RESPONSE_TEMPLATES = {
    "interested": """Great to hear from you, {{first_name}}!

{{personalized_response}}

You can get started here: {{signup_link}}

Once you're in, I'll handle everything from there. Just let me know if you have any questions.

{{sender_name}}""",
    "question": """Good question, {{first_name}}.

{{answer_to_question}}

Does that help? Happy to clarify further.

{{sender_name}}""",
    "objection_price": """I hear you, {{first_name}}.

{{value_justification}}

Many of our clients found that {{roi_example}}.

Worth exploring? {{signup_link}}

{{sender_name}}""",
    "objection_timing": """Totally understand, {{first_name}}.

No rush at all. {{soft_value_reminder}}

Feel free to bookmark this for when timing is better: {{signup_link}}

{{sender_name}}""",
    "not_interested": """No problem at all, {{first_name}}.

Thanks for letting me know. If anything changes down the road, feel free to reach out.

Best of luck with everything!

{{sender_name}}""",
}
