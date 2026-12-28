from otree.api import *
import random
from time import time

doc = """
Intro for Bandit Game, include control question.
Steps before lobby.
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
    NAME_IN_URL = 'intro_3b'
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

    # Control questions - updated for new scenarios
    control_question_1 = models.IntegerField(
        choices=[(0, '0'), (10, '10'), (5, '5')],
        widget=widgets.RadioSelect,
        label="Player D will gain"
    )
    control_question_2 = models.IntegerField(
        choices=[(4, '4'), (36, '36'), (40, '40')],
        widget=widgets.RadioSelect,
        label="Player A will gain"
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
        num_rounds = self.session.config.get('num_rounds', 1)
        num_rounds_str = "1 round" if num_rounds == 1 else f"{num_rounds} rounds"
        return {
            'num_rounds': num_rounds,
            'num_rounds_str': num_rounds_str,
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
        # Scenario 1: 100% tax rate, 10 points produced
        # Player D (100% tax): 0% of 10 = 0 points
        if values["control_question_1"] != 0:
            errors["control_question_1"] = 'Player D would receive 0 points. 10 - (100% tax rate × 10 points produced) = 10 - 10 = 0).'
            player.control_question_1_initial_correct = False  

        # Scenario 2: 10% tax rate, 40 points produced
        # Player A (10% tax): 10% × 40 = 4 
        if values["control_question_2"] != 4:
            errors["control_question_2"] = 'Player A would receive 4 points. 10% tax rate × 40 points produced = 4.'
            player.control_question_2_initial_correct = False

        return errors

    def before_next_page(player: Player, timeout_happened):
        player.time_control_q = last(player.participant, "ControlQ")
        player.time_total += last(player.participant, "ControlQ")

page_sequence = [Intro, ControlQ]