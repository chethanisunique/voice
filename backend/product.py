"""
Product definition for FlowDesk — swap this file to sell a different product.
"""

PRODUCT = {
    "name": "FlowDesk",
    "tagline": "AI-powered CRM and support — built for small businesses that want to grow faster.",
    "description": (
        "FlowDesk is an all-in-one AI CRM and customer support platform designed for "
        "small and mid-sized businesses. It unifies your contacts, deals, inbox, and "
        "helpdesk into one clean workspace — and uses AI to automate follow-ups, "
        "summarise conversations, and predict which leads are most likely to close."
    ),
    "features": [
        {
            "name": "AI Deal Coach",
            "detail": (
                "FlowDesk analyses every conversation and tells your reps exactly what "
                "to say next to move a deal forward — no guesswork."
            ),
        },
        {
            "name": "Unified Inbox",
            "detail": (
                "Email, WhatsApp, live chat, and support tickets all land in one place. "
                "The AI auto-tags, routes, and suggests replies."
            ),
        },
        {
            "name": "One-click Automation",
            "detail": (
                "Build follow-up sequences, task reminders, and customer journeys in "
                "minutes with a drag-and-drop workflow builder — no code needed."
            ),
        },
        {
            "name": "Live Analytics Dashboard",
            "detail": (
                "See pipeline health, response times, customer satisfaction scores, "
                "and revenue forecasts in real time."
            ),
        },
    ],
    "pricing": [
        {
            "plan": "Starter",
            "price_usd_per_month": 29,
            "seats": 3,
            "highlights": "Core CRM, unified inbox, basic automation, 5 000 contacts.",
        },
        {
            "plan": "Growth",
            "price_usd_per_month": 79,
            "seats": 10,
            "highlights": "Everything in Starter + AI Deal Coach, advanced workflows, 50 000 contacts.",
        },
        {
            "plan": "Scale",
            "price_usd_per_month": 199,
            "seats": "Unlimited",
            "highlights": "Everything in Growth + dedicated success manager, custom integrations, unlimited contacts.",
        },
    ],
    "objections": {
        "price": (
            "I completely understand — budget matters. Our Starter plan is only $29 a month "
            "and most customers save that in the first week just from cutting manual data entry. "
            "We also offer a 14-day free trial, no card required."
        ),
        "switching_cost": (
            "Switching feels daunting, I hear you. Our onboarding team migrates all your "
            "contacts and historical data for free, and most teams are fully live within "
            "two business days."
        ),
        "already_using_another_tool": (
            "That's great — it means you already see the value of a CRM. "
            "What usually brings teams to FlowDesk is the AI layer that tools like that don't have. "
            "Would a quick side-by-side comparison help?"
        ),
        "need_to_ask_boss": (
            "Totally makes sense — big decisions need the right stakeholders. "
            "I can send you a one-page ROI summary you can forward to them. "
            "Would that be helpful?"
        ),
        "security": (
            "Security is a top priority for us. FlowDesk is SOC 2 Type II certified, "
            "all data is encrypted at rest and in transit, and we never sell your data."
        ),
        "not_sure_it_will_work": (
            "That's a fair concern. The best way to know is to try it yourself — "
            "our 14-day trial is completely free and our team will set everything up for you."
        ),
    },
    "demo_offer": (
        "I'd love to show you FlowDesk live — a 20-minute personalised demo where you "
        "can see exactly how it would work for your business. Can we find 20 minutes "
        "on your calendar this week?"
    ),
    "trial_offer": (
        "We offer a 14-day free trial, no credit card needed. "
        "You can be up and running in under 10 minutes."
    ),
    "website": "https://flowdesk.ai",
}
