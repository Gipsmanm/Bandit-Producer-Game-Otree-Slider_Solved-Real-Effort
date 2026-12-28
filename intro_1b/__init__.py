from otree.api import *
import random
from time import time

doc = """
Intro for Bandit Game, include control question.
Steps before lobby.
Mode: 1 bandit (Player A) and 1 producer (Player B)
"""

# Utility functions
def track(page_name):
    def _track(cls):
        orig_get = cls.get
        orig_post = cls.post

        def _tracking_get(page):
            now = int(time())
            page.participant.vars[f'_tracking_get_timestamp_{page_name}'] = now
            if f'_tracking_first_timestamp_{page_name}' not in page.participant.vars:
                page.participant.vars[f'_tracking_first_timestamp_{page_name}'] = now
            if f'_tracking_post_timestamp_{page_name}' in page.participant.vars:
                del page.participant.vars[f'_tracking_post_timestamp_{page_name}']
            return orig_get(page)

        def _tracking_post(page):
            page.participant.vars[f'_tracking_post_timestamp_{page_name}'] = int(time())
            return orig_post(page)

        cls.get = _tracking_get
        cls.post = _tracking_post
        return cls

    return _track

def last(participant, page_name):
    return participant.vars[f'_tracking_post_timestamp_{page_name}'] - participant.vars[f'_tracking_get_timestamp_{page_name}']

# Constants
class C(BaseConstants):
    NAME_IN_URL = 'intro_1b'
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 1
    PAYMENT_RATE = 1

# Subsession
class Subsession(BaseSubsession):
    pass

# Group
class Group(BaseGroup):
    pass

# Player
class Player(BasePlayer):
    dynamic_label = models.StringField()
    terminated = models.BooleanField(initial=False)

    control_question_1_initial_correct = models.BooleanField(initial=True)
    control_question_2_initial_correct = models.BooleanField(initial=True)

    # Scenario I: Player A chose 100%, Player B produced 10 pts → Player B keeps?
    control_question_1 = models.IntegerField(
        choices=[(0, '0'), (5, '5'), (10, '10')],
        widget=widgets.RadioSelect,
        label="Player B keeps"
    )
    # Scenario II: Player A chose 10%, Player B produced 10 pts → Player A receives?
    control_question_2 = models.IntegerField(
        choices=[(1, '1'), (9, '9'), (10, '10')],
        widget=widgets.RadioSelect,
        label="Player A receives"
    )

    # Time tracking fields
    time_intro = models.FloatField()
    time_control_q = models.FloatField()
    time_total = models.FloatField()

# Creating session
def creating_session(subsession: Subsession):
    for player in subsession.get_players():
        player.time_total = 0

# Pages
@track("Intro")
class Intro(Page):
    def vars_for_template(self):
        num_rounds = self.session.config.get('num_rounds', 10)
        num_sliders = self.session.config.get('num_sliders', 10)
        num_rounds_str = "1 round" if num_rounds == 1 else f"{num_rounds} rounds"
        return {
            'num_rounds': num_rounds,
            'num_rounds_str': num_rounds_str,
            'num_sliders': num_sliders,
        }

    def before_next_page(player: Player, timeout_happened):
        player.time_intro = last(player.participant, "Intro")
        player.time_total += last(player.participant, "Intro")

@track("ControlQ")
class ControlQ(Page):
    form_model = 'player'
    form_fields = ['control_question_1', 'control_question_2']

    def error_message(player, values):
        errors = {}
        # Scenario I: A chose 100%, B produced 10 pts → B keeps 0
        if values["control_question_1"] != 0:
            errors["control_question_1"] = 'Player B would keep 0 points. 10 − (100% × 10) = 0.'
            player.control_question_1_initial_correct = False

        # Scenario II: A chose 10%, B produced 10 pts → A receives 1
        if values["control_question_2"] != 1:
            errors["control_question_2"] = 'Player A would receive 1 point. 10% × 10 = 1.'
            player.control_question_2_initial_correct = False

        return errors

    def before_next_page(player: Player, timeout_happened):
        player.time_control_q = last(player.participant, "ControlQ")
        player.time_total += last(player.participant, "ControlQ")

page_sequence = [Intro, ControlQ]
