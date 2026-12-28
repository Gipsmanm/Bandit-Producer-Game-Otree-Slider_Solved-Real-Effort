from os import environ

SESSION_CONFIGS = [
    dict(
        name='session_1b_10s_10r',
        display_name="session 1b_10s_10r - 1 bandit, 10 sliders, 10 rounds",
        app_sequence=['intro_1b', 'session_1b_10s_10r'],
        num_demo_participants=2,
        num_rounds=10,
        num_sliders=10,
    ),
    dict(
        name='session_1b_50s_10r',
        display_name="session_1b_50s_10r - 1 bandit, 50 sliders, 10 rounds",
        app_sequence=['intro_1b', 'session_1b_50s_10r'],
        num_demo_participants=2,
        num_rounds=10,
        num_sliders=50,
    ),
    dict(
        name='session_2b_10s_10r',
        display_name="session_2b_10s_10r - 2 bandits, 10 sliders, 10 rounds",
        app_sequence=['intro_2b', 'session_2b_10s_10r'],
        num_demo_participants=3,
        num_rounds=10,
        num_sliders=10,
        has_investment=False,
        has_allocation_choice=False,
    ),
    dict(
        name='session_2b_10s_10r_ps',
        display_name="session_2b_10s_10r_ps — 2 bandits, 10 sliders, 10 rounds (protection seeking / producer chooses)",
        app_sequence=['intro_2b', 'session_2b_10s_10r_ps'],
        num_demo_participants=3,
        num_rounds=10,
        num_sliders=10,
    ),
    dict(
        name='session_2b_10s_10r_taxred',
        display_name="2b_10s_10r_taxred — 2 bandits, 10 sliders, 10 rounds (tax reduction only)",
        app_sequence=['intro_2b', 'session_2b_10s_10r_taxred'],
        num_demo_participants=3,
        num_rounds=10,
        num_sliders=10,
        has_investment=True,
        has_allocation_choice=False,
    ),
    dict(
        name='session_2b_10s_10r_alloc',
        display_name="2b_10s_10r_alloc — 2 bandits, 10 sliders, 10 rounds (allocation + tax reduction)",
        app_sequence=['intro_2b', 'session_2b_10s_10r_alloc'],
        num_demo_participants=3,
        num_rounds=10,
        num_sliders=10,
        has_investment=True,
        has_allocation_choice=True,
    ),
    dict(
        name='session_3b_10s_1r',
        display_name="session_3b_10s_1r — 3 bandits, 10 sliders, 1 round",
        app_sequence=['intro_3b10s', 'session_3b_10s_1r'],
        num_demo_participants=4,
        num_rounds=1,
        num_sliders=10,
        real_world_currency_per_point=0.1,
    ),
    dict(
        name='session_3b_50s_1r',
        display_name="session_3b_50s_1r - 3 bandits, 50 sliders, 1 round",
        app_sequence=['intro', 'session_3b_50s_1r'],
        num_demo_participants=4,
        num_rounds=1,
        num_sliders=50,
    ),
    dict(
        name='session_3b_50s_10r',
        display_name="session_3b_50s_10r - 3 bandits, 50 sliders, 10 rounds",
        app_sequence=['intro', 'session_3b_50s_10r'],
        num_demo_participants=4,
        num_rounds=10,
        num_sliders=50,
    ),
]

SESSION_CONFIG_DEFAULTS = dict(
    real_world_currency_per_point=0.01, participation_fee=0.00, doc=""
)

PARTICIPANT_FIELDS = ['assignmentId', 'projectId']
SESSION_FIELDS = []

LANGUAGE_CODE = 'en'
REAL_WORLD_CURRENCY_CODE = 'USD'
USE_POINTS = True

ADMIN_USERNAME = 'ADMIN'
ADMIN_PASSWORD = environ.get('OTREE_ADMIN_PASSWORD', 'default_password')

DEMO_PAGE_INTRO_HTML = """ """

SECRET_KEY = 'SECRET-KEY'
INSTALLED_APPS = ['otree', 'sliders']
