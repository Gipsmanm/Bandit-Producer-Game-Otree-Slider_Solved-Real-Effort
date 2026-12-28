from otree.api import *
import random
from utils.live_utils import live_page, live_method
from time import time

doc = """
Protection-seeking game: 2 Bandits (A, B) and 1 Producer (C).
Key mechanic: Producer sees both tax rates and CHOOSES who to pay BEFORE producing.
  - Default: both Bandits receive their share automatically (proportional split if sum > 100%)
  - Bandit A only: Bandit A gets tax_A% of production; Bandit B gets 0
  - Bandit B only: Bandit B gets tax_B% of production; Bandit A gets 0
This choice is visible to all players on the Results page.
Bandits set rates simultaneously (each is blind to the other's choice).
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
    return (
        participant.vars.get(f'_tracking_post_timestamp_{page_name}', 0)
        - participant.vars.get(f'_tracking_get_timestamp_{page_name}', 0)
    )


class C(BaseConstants):
    NAME_IN_URL = '2b_ps'
    PLAYERS_PER_GROUP = 3
    NUM_ROUNDS = 10
    TAX_MIN = 0
    TAX_MAX = 100
    NUM_SLIDERS = 10
    SLIDER_RANGE = 10
    MAX_OFFSET = 50
    TASK_TIMEOUT = 100
    TIMEOUT_PLAYERPAGES = 30
    TIMEOUT_ALLOCATION = 45
    TIMEOUT_RESULTS = 40
    TIMEOUT_SURVEY = 120
    CHOICES = [(i, str(i)) for i in range(9)]


class Subsession(BaseSubsession):
    pass


class Group(BaseGroup):
    tax_amount_A = models.IntegerField(min=C.TAX_MIN, max=C.TAX_MAX, label="")
    tax_amount_B = models.IntegerField(min=C.TAX_MIN, max=C.TAX_MAX, label="")
    allocation_choice = models.StringField(blank=True)


class Player(BasePlayer):
    participant_label = models.StringField()
    dynamic_label = models.StringField()
    sliders_solved = models.IntegerField(initial=0)
    total_score = models.IntegerField(initial=0)
    terminated = models.BooleanField(initial=False)
    isBot = models.BooleanField(initial=False)
    dynamic_label_bandit_1 = models.StringField(blank=True)
    dynamic_label_bandit_2 = models.StringField(blank=True)
    dynamic_label_producer = models.StringField(blank=True)
    explain_decision = models.LongStringField(blank=True)

    # Schwartz values survey
    power = models.IntegerField(
        choices=C.CHOICES,
        label="POWER (social power, authority, wealth)",
        widget=widgets.RadioSelectHorizontal()
    )
    achievement = models.IntegerField(
        choices=C.CHOICES,
        label="ACHIEVEMENT (success, capability, ambition, influence on people and events)",
        widget=widgets.RadioSelectHorizontal()
    )
    hedonism = models.IntegerField(
        choices=C.CHOICES,
        label="HEDONISM (gratification of desires, enjoyment in life, self-indulgence)",
        widget=widgets.RadioSelectHorizontal()
    )
    stimulation = models.IntegerField(
        choices=C.CHOICES,
        label="STIMULATION (daring, a varied and challenging life, an exciting life)",
        widget=widgets.RadioSelectHorizontal()
    )
    self_direction = models.IntegerField(
        choices=C.CHOICES,
        label="SELF-DIRECTION (creativity, freedom, curiosity, independence, choosing one's own goals)",
        widget=widgets.RadioSelectHorizontal()
    )
    universalism = models.IntegerField(
        choices=C.CHOICES,
        label="UNIVERSALISM (broad-mindedness, beauty of nature and arts, social justice, a world at peace, equality, wisdom, unity with nature, environmental protection)",
        widget=widgets.RadioSelectHorizontal()
    )
    benevolence = models.IntegerField(
        choices=C.CHOICES,
        label="BENEVOLENCE (helpfulness, honesty, forgiveness, loyalty, responsibility)",
        widget=widgets.RadioSelectHorizontal()
    )
    tradition = models.IntegerField(
        choices=C.CHOICES,
        label="TRADITION (respect for tradition, humbleness, accepting one's portion in life, devotion, modesty)",
        widget=widgets.RadioSelectHorizontal()
    )
    conformity = models.IntegerField(
        choices=C.CHOICES,
        label="CONFORMITY (obedience, honoring parents and elders, self-discipline, politeness)",
        widget=widgets.RadioSelectHorizontal()
    )
    security = models.IntegerField(
        choices=C.CHOICES,
        label="SECURITY (national security, family security, social order, cleanliness, reciprocation of favors)",
        widget=widgets.RadioSelectHorizontal()
    )
    if_you_assigned = models.IntegerField(min=0, max=100, blank=True,
        label="If you were assigned the opposite role, what would be your decision?")
    if_you_assigned_playera_1 = models.IntegerField(min=0, max=100, blank=True,
        label="If you were assigned the role of Player A, what decision would you make?")
    if_you_assigned_playera_2 = models.IntegerField(min=0, max=100, blank=True,
        label="If you were assigned the role of Player A, what decision would you make?")

    time_player_a = models.FloatField(initial=0.0)
    time_player_b = models.FloatField(initial=0.0)
    time_allocation = models.FloatField(initial=0.0)
    time_sliders = models.FloatField(initial=0.0)
    time_results = models.FloatField(initial=0.0)
    time_survey = models.FloatField(initial=0.0)
    time_total = models.FloatField(initial=0.0)
    role_name = models.StringField()

    def role(self):
        if self.id_in_group in (1, 2):
            self.role_name = 'Bandit'
            self.dynamic_label = 'Bandit'
        else:
            self.role_name = 'Producer'
            self.dynamic_label = 'Producer'


class Slider(ExtraModel):
    player = models.Link(Player)
    name = models.StringField()
    offset = models.IntegerField()
    initial = models.IntegerField()
    value = models.IntegerField()
    solved = models.BooleanField(initial=False)


def generate_slider(player: Player, idx: int):
    offset = random.randint(0, C.MAX_OFFSET)
    value = random.randint(1, C.SLIDER_RANGE) * random.choice([-1, +1])
    return Slider.create(player=player, name=f"s{idx}", offset=offset, initial=value, value=value)


def generate_sliders(player):
    for slider in Slider.filter(player=player):
        slider.delete()
    return [generate_slider(player, i + 1) for i in range(C.NUM_SLIDERS)]


def creating_session(subsession: Subsession):
    for player in subsession.get_players():
        player.participant.vars['participantId'] = subsession.session.config.get('participantId')
        player.participant.vars['assignmentId'] = subsession.session.config.get('assignmentId')
        player.participant.vars['projectId'] = subsession.session.config.get('projectId')
        generate_sliders(player)
        player.role()
        player.time_total = 0.0


def format_progress(player: Player):
    return {
        "total": C.NUM_SLIDERS,
        "solved": player.sliders_solved,
        "score": player.total_score,
        "terminated": player.terminated,
    }


def format_slider(slider: Slider):
    return {"name": slider.name, "value": slider.value, "margins": {'l': slider.offset, 'r': C.MAX_OFFSET - slider.offset}}


def format_feedback(slider: Slider):
    return {"name": slider.name, "solved": slider.solved}


def _choice_label(choice):
    if choice == 'A':
        return 'Player A only'
    elif choice == 'B':
        return 'Player B only'
    return 'Both A & B'


def set_payoffs(group: Group):
    pA = group.get_player_by_id(1)
    pB = group.get_player_by_id(2)
    pC = group.get_player_by_id(3)
    tax_A = group.field_maybe_none('tax_amount_A') or 0
    tax_B = group.field_maybe_none('tax_amount_B') or 0
    production = pC.sliders_solved
    choice = group.field_maybe_none('allocation_choice') or 'default'

    if choice == 'A':
        pA.payoff = round(production * tax_A / 100)
        pB.payoff = 0
        pC.payoff = production - pA.payoff
    elif choice == 'B':
        pA.payoff = 0
        pB.payoff = round(production * tax_B / 100)
        pC.payoff = production - pB.payoff
    else:  # default: both bandits receive their share
        total_tax = tax_A + tax_B
        if total_tax <= 100:
            pA.payoff = round(production * tax_A / 100)
            pB.payoff = round(production * tax_B / 100)
            pC.payoff = max(0, production - pA.payoff - pB.payoff)
        else:
            # Proportional split when combined tax exceeds 100%
            pA.payoff = round(production * tax_A / (tax_A + tax_B))
            pB.payoff = production - pA.payoff
            pC.payoff = 0


def _get_round_row(player, current_round, pending=False):
    """Build one row of round history for the results table.

    pending=True  → current round shows 'pending' (used on bandit/choice pages, before production)
    pending=False → show actual values for all rounds (used on Results/Reflection pages)
    """
    group = current_round.group
    tax_A = group.field_maybe_none('tax_amount_A')
    tax_B = group.field_maybe_none('tax_amount_B')
    choice = group.field_maybe_none('allocation_choice') or 'default'
    pC = group.get_player_by_id(3)
    is_current = player.round_number == current_round.round_number
    show_pending = pending and is_current

    return {
        'round_number': current_round.round_number,
        'tax_amount_A': tax_A if tax_A is not None else '—',
        'tax_amount_B': tax_B if tax_B is not None else '—',
        'allocation_choice': _choice_label(choice),
        'round_sliders_solved': 'pending' if show_pending else pC.sliders_solved,
        'payoff': 'pending' if show_pending else current_round.payoff,
    }


def get_data_for_player_pages(player):
    """Data for Bandit pages (PlayerA, PlayerB): round history + current-round context."""
    tax_A = player.group.field_maybe_none('tax_amount_A') or 0
    tax_B = player.group.field_maybe_none('tax_amount_B') or 0
    total_tax = tax_A + tax_B

    round_results = [_get_round_row(player, r, pending=True) for r in player.in_all_rounds()]

    return {
        'round_number': player.round_number,
        'num_rounds': C.NUM_ROUNDS,
        'total_tax_amount': total_tax,
        'task_timeout': C.TASK_TIMEOUT,
        'task_timeout_minutes': "{:.1f}".format(C.TASK_TIMEOUT / 60),
        'round_results': round_results,
    }


def get_common_data(player):
    """Full round data for Results and Reflection pages."""
    tax_A = player.group.field_maybe_none('tax_amount_A') or 0
    tax_B = player.group.field_maybe_none('tax_amount_B') or 0
    total_tax = tax_A + tax_B
    choice = player.group.field_maybe_none('allocation_choice') or 'default'

    # Effective received percentages this round
    if choice == 'A':
        received_A = tax_A
        received_B = 0
    elif choice == 'B':
        received_A = 0
        received_B = tax_B
    else:
        if total_tax <= 100:
            received_A, received_B = tax_A, tax_B
        else:
            received_A = round(100 * tax_A / total_tax) if total_tax else 0
            received_B = 100 - received_A

    round_results = []
    total_payoff = 0
    for r in player.in_all_rounds():
        row = _get_round_row(player, r, pending=False)  # show actual values on Results/Reflection
        round_results.append(row)
        total_payoff += (r.payoff or 0)

    pC = player.group.get_player_by_id(3)

    return {
        'round_number': player.round_number,
        'num_rounds': C.NUM_ROUNDS,
        'id_in_group': player.id_in_group,
        'tax_amount_A': tax_A,
        'tax_amount_B': tax_B,
        'total_tax_amount': total_tax,
        'total_tax_capped': min(total_tax, 100),
        'allocation_choice': choice,
        'allocation_choice_label': _choice_label(choice),
        'tax_amount_received_A': received_A,
        'tax_amount_received_B': received_B,
        'round_sliders_solved': pC.sliders_solved,
        'round_results': round_results,
        'total_payoff': total_payoff,
    }


# ─── Pages ────────────────────────────────────────────────────────────────────

class Lobby(WaitPage):
    title_text = "Please wait for the other participants to join."
    body_text = (
        "Thank you for participating! Please wait while other participants join. "
        "We expect this to take a few minutes."
    )
    group_by_arrival_time = True

    def is_displayed(self):
        return self.round_number < 2


@track("PlayerA")
class PlayerA(Page):
    timeout_seconds = C.TIMEOUT_PLAYERPAGES
    form_model = 'group'
    form_fields = ['tax_amount_A']

    def is_displayed(self):
        return self.id_in_group == 1

    def before_next_page(self, timeout_happened):
        self.time_player_a = last(self.participant, "PlayerA")
        self.time_total += last(self.participant, "PlayerA")
        if timeout_happened:
            self.isBot = True
            self.group.tax_amount_A = random.randint(C.TAX_MIN, C.TAX_MAX)

    def vars_for_template(self):
        return get_data_for_player_pages(self)


@track("PlayerB")
class PlayerB(Page):
    timeout_seconds = C.TIMEOUT_PLAYERPAGES
    form_model = 'group'
    form_fields = ['tax_amount_B']

    def is_displayed(self):
        return self.id_in_group == 2

    def before_next_page(self, timeout_happened):
        self.time_player_b = last(self.participant, "PlayerB")
        self.time_total += last(self.participant, "PlayerB")
        if timeout_happened:
            self.isBot = True
            self.group.tax_amount_B = random.randint(C.TAX_MIN, C.TAX_MAX)

    def vars_for_template(self):
        return get_data_for_player_pages(self)


class WaitForProducer(WaitPage):
    template_name = 'session_2b_10s_10r_ps/WaitForProducer.html'

    def vars_for_template(self):
        data = get_data_for_player_pages(self)
        round_results = [r for r in data['round_results'] if r['round_number'] < self.round_number]
        if self.id_in_group == 3:
            title_text = "Please wait for Players A and B."
            body_text = "Players A and B are choosing their rates. You'll continue automatically once both have submitted."
        else:
            title_text = "Please wait for the other player."
            body_text = "Please wait while the other player finishes choosing their rate."
        return {
            'title_text': title_text,
            'body_text': body_text,
            'round_results': round_results,
        }


@track("AllocationChoice")
class AllocationChoice(Page):
    """Producer sees both tax rates and chooses the allocation BEFORE producing."""
    form_model = 'group'
    form_fields = ['allocation_choice']
    timeout_seconds = C.TIMEOUT_ALLOCATION

    def is_displayed(self):
        return self.id_in_group == 3

    def before_next_page(self, timeout_happened):
        self.time_allocation = last(self.participant, "AllocationChoice")
        self.time_total += last(self.participant, "AllocationChoice")
        if timeout_happened or not self.group.field_maybe_none('allocation_choice'):
            self.group.allocation_choice = random.choice(['default', 'A', 'B'])

    def vars_for_template(self):
        data = get_data_for_player_pages(self)
        tax_A = self.group.field_maybe_none('tax_amount_A') or 0
        tax_B = self.group.field_maybe_none('tax_amount_B') or 0
        total_tax = tax_A + tax_B
        total_tax_capped = min(total_tax, 100)
        data.update({
            'tax_amount_A': tax_A,
            'tax_amount_B': tax_B,
            'total_tax': total_tax,
            'total_tax_capped': total_tax_capped,
            'keep_default': max(0, 100 - total_tax_capped),
            'keep_if_A': 100 - tax_A,
            'keep_if_B': 100 - tax_B,
        })
        return data


@track("Sliders")
@live_page
class Sliders(Page):
    timeout_seconds = C.TASK_TIMEOUT

    def is_displayed(self):
        return self.id_in_group == 3

    def vars_for_template(self):
        sliders = Slider.filter(player=self)
        tax_A = self.group.field_maybe_none('tax_amount_A') or 0
        tax_B = self.group.field_maybe_none('tax_amount_B') or 0
        choice = self.group.field_maybe_none('allocation_choice') or 'default'

        if choice == 'A':
            effective_tax = tax_A
        elif choice == 'B':
            effective_tax = tax_B
        else:
            effective_tax = min(tax_A + tax_B, 100)

        return {
            'sliders': [format_slider(s) for s in sliders],
            'progress': format_progress(self),
            'round_number': self.round_number,
            'num_rounds': C.NUM_ROUNDS,
            'total_tax_amount': effective_tax,  # used by JS dynamic counter
            'effective_tax': effective_tax,
            'allocation_choice': choice,
            'tax_amount_A': tax_A,
            'tax_amount_B': tax_B,
            'keep_if_A': 100 - tax_A,
            'keep_if_B': 100 - tax_B,
            'keep_default': max(0, 100 - min(tax_A + tax_B, 100)),
        }

    def js_vars(self):
        return {"progress": format_progress(self)}

    @live_method("move")
    def handle_move(self, data: dict):
        [slider] = Slider.filter(player=self, name=data["name"])
        evaluate_move(self, slider, data)
        yield "feedback", format_feedback(slider)
        yield "progress", format_progress(self)

    def before_next_page(self, timeout_happened):
        self.time_sliders = last(self.participant, "Sliders")
        self.time_total += last(self.participant, "Sliders")
        if timeout_happened and all(not s.solved for s in Slider.filter(player=self)):
            self.isBot = True
            self.sliders_solved = random.randint(0, C.NUM_SLIDERS)


def evaluate_move(player: Player, slider: Slider, move: dict):
    was_solved = slider.solved
    slider.value = move["value"]
    slider.solved = slider.value == 0
    if was_solved != slider.solved:
        if slider.solved:
            player.sliders_solved += 1
        else:
            player.sliders_solved -= 1
    if player.sliders_solved == C.NUM_SLIDERS:
        player.terminated = True


class ResultsWaitPage(WaitPage):
    after_all_players_arrive = set_payoffs
    template_name = 'session_2b_10s_10r_ps/ResultsWaitPage.html'

    def vars_for_template(self):
        data = get_data_for_player_pages(self)
        round_results = [r for r in data['round_results'] if r['round_number'] < self.round_number]
        if self.id_in_group == 3:
            title_text = "Please wait"
            body_text = "Finalizing this round's results."
        else:
            title_text = "Please wait"
            body_text = "Player C is completing the production task."
        return {
            'title_text': title_text,
            'body_text': body_text,
            'round_results': round_results,
        }


@track("Results")
class Results(Page):
    timeout_seconds = C.TIMEOUT_RESULTS

    def vars_for_template(self):
        return get_common_data(self)

    def before_next_page(self, timeout_happened):
        self.time_results = last(self.participant, "Results")
        self.time_total += last(self.participant, "Results")
        if timeout_happened:
            self.isBot = True


@track("Reflection")
class Reflection(Page):
    form_model = 'player'
    form_fields = ['explain_decision']

    def is_displayed(self):
        return self.round_number == C.NUM_ROUNDS

    def vars_for_template(self):
        return get_common_data(self)


@track("Survey")
class Survey(Page):
    form_model = 'player'
    form_fields = [
        'power', 'achievement', 'hedonism', 'stimulation', 'self_direction',
        'universalism', 'benevolence', 'tradition', 'conformity', 'security',
        'if_you_assigned',
        'if_you_assigned_playera_1',
        'if_you_assigned_playera_2',
    ]

    def is_displayed(self):
        return self.round_number == C.NUM_ROUNDS

    def vars_for_template(self):
        tax_A_r1 = self.in_round(1).group.tax_amount_A
        tax_B_r1 = self.in_round(1).group.tax_amount_B
        total_r1 = min(tax_A_r1 + tax_B_r1, 100)

        tax_A_rN = self.in_round(C.NUM_ROUNDS).group.tax_amount_A
        tax_B_rN = self.in_round(C.NUM_ROUNDS).group.tax_amount_B
        total_rN = min(tax_A_rN + tax_B_rN, 100)

        if self.id_in_group in (1, 2):
            self.dynamic_label_bandit_1 = (
                f"If you had been assigned the role of Player C, and Player A set "
                f"<strong>{tax_A_r1}%</strong> and Player B set <strong>{tax_B_r1}%</strong> "
                f"(combined: <strong>{total_r1}%</strong>), how much would you have produced (0–10)?"
            )
            if tax_A_r1 != tax_A_rN or tax_B_r1 != tax_B_rN:
                self.dynamic_label_bandit_2 = (
                    f"If you had been assigned the role of Player C, and Player A set "
                    f"<strong>{tax_A_rN}%</strong> and Player B set <strong>{tax_B_rN}%</strong> "
                    f"(combined: <strong>{total_rN}%</strong>), how much would you have produced (0–10)?"
                )
        else:
            self.dynamic_label_producer = (
                "If you had been assigned the role of Player A or Player B, "
                "what percentage (0–100) of Player C's production would you have claimed for yourself?"
            )

        return {
            'dynamic_label_bandit_1': self.field_maybe_none('dynamic_label_bandit_1') or '',
            'dynamic_label_bandit_2': self.field_maybe_none('dynamic_label_bandit_2') or '',
            'dynamic_label_producer': self.field_maybe_none('dynamic_label_producer') or '',
        }

    def before_next_page(self, timeout_happened):
        self.time_survey = last(self.participant, "Survey")
        self.time_total += last(self.participant, "Survey")


class ThankYou(Page):
    def is_displayed(self):
        return self.round_number == C.NUM_ROUNDS


page_sequence = [
    Lobby,
    PlayerA,           # Bandit A: sets tax_amount_A (simultaneous with PlayerB)
    PlayerB,           # Bandit B: sets tax_amount_B (simultaneous with PlayerA)
    WaitForProducer,   # All sync; bandits wait here while Producer decides + produces
    AllocationChoice,  # Producer only: sees both rates, chooses who to pay
    Sliders,           # Producer only: produces sliders
    ResultsWaitPage,   # All sync; set_payoffs fires here
    Results,
    Reflection,
    Survey,
    ThankYou,
]
