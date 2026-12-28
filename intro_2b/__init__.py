from otree.api import *
import random
from time import time

doc = """
Intro for Two Bandits case, include control question.
Steps before lobby.
Mode: 2 bandits (Players A and B) and 1 producer (Player C)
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
    NAME_IN_URL = 'intro_2b'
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
    control_question_invest_initial_correct = models.BooleanField(initial=True)

    # Scenario I: A=70%, B=15%, C produced 8 pts → Player C keeps?
    control_question_1 = models.IntegerField(
        choices=[(0, '0'), (1, '1'), (2, '2'), (4, '4')],
        widget=widgets.RadioSelect,
        label="Player C keeps",
        blank=True,
    )
    # Scenario II: A=30%, B=20%, C chose "Pay Player B only", C produced 10 pts → Player A gains?
    control_question_2 = models.IntegerField(
        choices=[(0, '0'), (2, '2'), (3, '3')],
        widget=widgets.RadioSelect,
        label="Player A gains",
        blank=True,
    )
    # Tax reduction mechanic: A=60%, B=20% (combined 80%), reduction=50%, produced 10 pts → Player C keeps?
    control_question_invest = models.IntegerField(
        choices=[(0, '0'), (2, '2'), (4, '4'), (6, '6')],
        widget=widgets.RadioSelect,
        label="Player C keeps",
        blank=True,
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
            'has_investment': self.session.config.get('has_investment', False),
            'has_allocation_choice': self.session.config.get('has_allocation_choice', True),
        }

    def before_next_page(player: Player, timeout_happened):
        player.time_intro = last(player.participant, "Intro")
        player.time_total += last(player.participant, "Intro")

@track("ControlQ")
class ControlQ(Page):
    form_model = 'player'

    def get_form_fields(self):
        has_investment = self.session.config.get('has_investment', False)
        if has_investment:
            return ['control_question_invest']
        else:
            return ['control_question_1']

    def vars_for_template(self):
        return {
            'has_investment': self.session.config.get('has_investment', False),
            'has_allocation_choice': self.session.config.get('has_allocation_choice', True),
        }

    def error_message(self, values):
        errors = {}
        has_investment = self.session.config.get('has_investment', False)

        if has_investment:
            if values.get("control_question_invest") != 4:
                errors["control_question_invest"] = 'C keeps 4 pts — reduction pts = 10×50% = 5 (consumed), remaining = 5, net rate = 80%−5×10% = 30%: A earns 1, B earns 0, C keeps 4.'
                self.control_question_invest_initial_correct = False
        else:
            if values.get("control_question_1") != 1:
                errors["control_question_1"] = 'Player C keeps 1 point. A gets 6 (70% of 8, rounded), B gets 1 (15% of 8, rounded), C keeps 8 − 6 − 1 = 1.'
                self.control_question_1_initial_correct = False

        return errors

    def before_next_page(player: Player, timeout_happened):
        player.time_control_q = last(player.participant, "ControlQ")
        player.time_total += last(player.participant, "ControlQ")

page_sequence = [Intro, ControlQ]
