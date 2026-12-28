from otree.api import *
import random
from time import time

doc = """
Intro for 3-Bandit Game (10 sliders), includes control questions.
Steps before lobby.
"""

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


class C(BaseConstants):
    NAME_IN_URL = 'intro_3b10s'
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 1
    PAYMENT_RATE = 1


class Subsession(BaseSubsession):
    pass


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    dynamic_label = models.StringField()
    terminated = models.BooleanField(initial=False)

    control_question_1_initial_correct = models.BooleanField(initial=True)
    control_question_2_initial_correct = models.BooleanField(initial=True)

    # Scenario 1: 100% total tax, 10 pts produced → Player D gains 0
    control_question_1 = models.IntegerField(
        choices=[(0, '0'), (10, '10'), (5, '5')],
        widget=widgets.RadioSelect,
        label="Player D will gain"
    )
    # Scenario 2: 60% total tax (A=B=C=20%), 10 pts produced → bandits together gain 6
    control_question_2 = models.IntegerField(
        choices=[(6, '6'), (4, '4'), (10, '10')],
        widget=widgets.RadioSelect,
        label="Players A, B and C together will gain"
    )

    time_intro = models.FloatField()
    time_control_q = models.FloatField()
    time_total = models.FloatField()


def creating_session(subsession: Subsession):
    for player in subsession.get_players():
        player.time_total = 0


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
        # Scenario 1: 100% total tax, 10 pts produced → Player D gains 0
        if values["control_question_1"] != 0:
            errors["control_question_1"] = 'Player D would receive 0 points. Total tax is 100%, so the entire production goes to Players A, B, and C: 10 − (100% × 10) = 0.'
            player.control_question_1_initial_correct = False

        # Scenario 2: 60% total tax (A=B=C=20%), 10 pts produced → 60% × 10 = 6
        if values["control_question_2"] != 6:
            errors["control_question_2"] = 'Players A, B and C together would receive 6 points: 60% × 10 points produced = 6.'
            player.control_question_2_initial_correct = False

        return errors

    def before_next_page(player: Player, timeout_happened):
        player.time_control_q = last(player.participant, "ControlQ")
        player.time_total += last(player.participant, "ControlQ")


page_sequence = [Intro, ControlQ]
