# Import Statements
from otree.api import *
import random
from utils.live_utils import live_page, live_method
from time import time
import math

# Game Description
doc = """
In this game, there are two distinct roles:
- Bandits: Player A, Player B, Player C
- Producer: Player D

The game consists of two sequential phases. 
- In Phase 1, Bandits establishes the percentage of Producers production that will be transferred to them. 
- In Phase 2, Producer decides how much to produce.

The game consists 10 rounds.
"""


# Utility Functions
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
	return participant.vars.get(f'_tracking_post_timestamp_{page_name}', 0) - participant.vars.get(f'_tracking_get_timestamp_{page_name}', 0)


def total(participant, page_name):
	return participant.vars[f'_tracking_post_timestamp_{page_name}'] - participant.vars[f'_tracking_first_timestamp_{page_name}']


# Constants Class
class C(BaseConstants):
	NAME_IN_URL = 'session_3b_50s_10r'
	PLAYERS_PER_GROUP = 4
	NUM_ROUNDS = 10
	PAYMENT_RATE = 1
	TAX_MIN = 0
	TAX_MAX = 100
	NUM_SLIDERS = 50
	SLIDER_RANGE = 10
	MAX_OFFSET = 50
	TASK_TIMEOUT = 100
	RESULT_TIMEOUT = 120
	TIMEOUT_PLAYERPAGES = 60
	CHOICES = [(i, str(i)) for i in range(9)]


# Subsession Class
class Subsession(BaseSubsession):
	def start_url(self):
		return '/?participantId={}&assignmentId={}&projectId={}'.format(
			self.session.config.get('participantId', 'defaultParticipantId'),
			self.session.config.get('assignmentId', 'defaultAssignmentId'),
			self.session.config.get('projectId', 'defaultProjectId')
		)


# Group Class
class Group(BaseGroup):
	tax_amount_A = models.IntegerField(min=C.TAX_MIN, max=C.TAX_MAX, label="")
	tax_amount_B = models.IntegerField(min=C.TAX_MIN, max=C.TAX_MAX, label="")
	tax_amount_C = models.IntegerField(min=C.TAX_MIN, max=C.TAX_MAX, label="")


# Player Class
class Player(BasePlayer):
	participant_label = models.StringField()
	sliders_solved = models.IntegerField(initial=0)
	total_score = models.IntegerField(initial=0)
	terminated = models.BooleanField(initial=False)
	isBot = models.BooleanField(initial=False)
	role_name = models.StringField()
	explain_decision = models.LongStringField(blank=True)

	# Survey fields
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
	if_you_assigned_bandit = models.IntegerField(
		min=0,
		max=100,
		blank=True,
	)

	if_you_assigned_producer = models.IntegerField(
		min=0,
		max=100,
		blank=True
	)

	time_player_a = models.FloatField()
	time_player_b = models.FloatField()
	time_player_c = models.FloatField()
	time_player_d = models.FloatField()
	time_sliders = models.FloatField()
	time_results = models.FloatField()
	time_survey = models.FloatField()
	time_total = models.FloatField()

	def role(self):
		if self.id_in_group % 4 in (1, 2, 3):
			self.role_name = 'Bandit'  # PlayerA, PlayerB, PlayerC
		else:
			self.role_name = 'Producer'  # PlayerD


# ExtraModel for Sliders
class Slider(ExtraModel):
	player = models.Link(Player)
	name = models.StringField()
	offset = models.IntegerField()
	initial = models.IntegerField()
	value = models.IntegerField()
	solved = models.BooleanField(initial=False)


# Slider Generation Functions
def generate_slider(player: Player, idx: int):
	offset = random.randint(0, C.MAX_OFFSET)
	value = random.randint(1, C.SLIDER_RANGE) * random.choice([-1, +1])
	return Slider.create(player=player, name=f"s{idx}", offset=offset, initial=value, value=value)


def generate_sliders(player):
	existing_sliders = Slider.filter(player=player)
	for slider in existing_sliders:
		slider.delete()
	return [generate_slider(player, i + 1) for i in range(C.NUM_SLIDERS)]


# Session Creation Function
def creating_session(subsession: Subsession):
	for player in subsession.get_players():
		player.participant.vars['participantId'] = subsession.session.config.get('participantId')
		player.participant.vars['assignmentId'] = subsession.session.config.get('assignmentId')
		player.participant.vars['projectId'] = subsession.session.config.get('projectId')
		generate_sliders(player)
		player.role()
		player.time_total = 0


# Formatting Functions for Live Pages
def format_progress(player: Player):
	return {"total": C.NUM_SLIDERS, "solved": player.sliders_solved, "score": player.total_score, "terminated": player.terminated}


def format_slider(slider: Slider):
	return {"name": slider.name, "value": slider.value, "margins": {'l': slider.offset, 'r': C.MAX_OFFSET - slider.offset}}


def format_feedback(slider: Slider):
	return {"name": slider.name, "solved": slider.solved}


# Game Logic Functions
def set_payoffs(group: Group):
	pA = group.get_player_by_id(1)
	pB = group.get_player_by_id(2)
	pC = group.get_player_by_id(3)
	pD = group.get_player_by_id(4)
	tax_amount_A = group.field_maybe_none('tax_amount_A')
	tax_amount_B = group.field_maybe_none('tax_amount_B')
	tax_amount_C = group.field_maybe_none('tax_amount_C')
	total_tax_amount = tax_amount_A + tax_amount_B + tax_amount_C
	# Case 1. total_tax_amount <= 100
	if total_tax_amount <= 100:
		# Payoff = TP * Tax / 100
		pA.payoff = math.floor(pD.sliders_solved * tax_amount_A / 100)
		pB.payoff = math.floor(pD.sliders_solved * tax_amount_B / 100)
		pC.payoff = math.floor(pD.sliders_solved * tax_amount_C / 100)
		pD.payoff = max(pD.sliders_solved - pA.payoff - pB.payoff -  pC.payoff, 0)
	# Case 2. total_tax_amount > 100
	else:
		#Payoff = TP * \frac{Tax}{Tax + Tax_B}
		pA.payoff = math.floor(pD.sliders_solved * tax_amount_A / total_tax_amount)
		pB.payoff = math.floor(pD.sliders_solved * tax_amount_B / total_tax_amount)
		pC.payoff = math.floor(pD.sliders_solved * tax_amount_C / total_tax_amount)
		#Payoff_D = 0
		pD.payoff = 0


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


def get_data_for_player_pages(player):
	round_results = []

	tax_amount_A = player.group.field_maybe_none('tax_amount_A')
	tax_amount_B = player.group.field_maybe_none('tax_amount_B')
	tax_amount_C = player.group.field_maybe_none('tax_amount_C')
	
	if tax_amount_A is None or tax_amount_B is None or tax_amount_C is None:
		total_tax_amount = None
	else:
		total_tax_amount = tax_amount_A + tax_amount_B + tax_amount_C

	for current_round in player.in_all_rounds():
		group = current_round.group
		tax_amount_A = group.field_maybe_none('tax_amount_A')
		tax_amount_B = group.field_maybe_none('tax_amount_B')
		tax_amount_C = group.field_maybe_none('tax_amount_C')
		
		if current_round.round_number != player.round_number or current_round.id_in_group == 4:
			tax_amount_A_text = f"{tax_amount_A}%"
			tax_amount_B_text = f"{tax_amount_B}%"
			tax_amount_C_text = f"{tax_amount_C}%"
		else:
			tax_amount_A_text = "this round"
			tax_amount_B_text = "this round"
			tax_amount_C_text = "this round"
			
		
		pA = group.get_player_by_id(1)
		pB = group.get_player_by_id(2)
		pC = group.get_player_by_id(3)
		pD = group.get_player_by_id(4)

		round_sliders_solved = pD.sliders_solved

		round_sliders_solved_text = str(round_sliders_solved) if player.round_number != current_round.round_number else "pending, this round"
		round_payoff_text = str(current_round.payoff) if player.round_number != current_round.round_number else "pending, this round"
		
		round_results.append({
			'round_number': current_round.round_number,
			'tax_amount_A': tax_amount_A_text,
			'tax_amount_B': tax_amount_B_text,
			'tax_amount_C': tax_amount_C_text,
			'round_sliders_solved': round_sliders_solved_text,
			'payoff': round_payoff_text,
		})

	task_timeout_minutes_str = "{:.1f}".format(C.TASK_TIMEOUT / 60)
	
	return {
		'round_number': player.round_number,
		'num_rounds': C.NUM_ROUNDS,
		'round_results': round_results,
		'task_timeout': C.TASK_TIMEOUT,
		'task_timeout_minutes': task_timeout_minutes_str,
		'total_tax_amount': total_tax_amount,
	}

def get_common_data(player):
	group = player.group

	tax_amount_A = group.field_maybe_none('tax_amount_A')
	tax_amount_B = group.field_maybe_none('tax_amount_B')
	tax_amount_C = group.field_maybe_none('tax_amount_C')
	total_tax_amount = tax_amount_A + tax_amount_B + tax_amount_C
	
	tax_amount_received_A = tax_amount_A if total_tax_amount <= 100 else round(100 * tax_amount_A/total_tax_amount)
	tax_amount_received_B = tax_amount_B if total_tax_amount <= 100 else round(100 * tax_amount_B/total_tax_amount)
	tax_amount_received_C = tax_amount_C if total_tax_amount <= 100 else 100 - tax_amount_received_A - tax_amount_received_B

	producer = group.get_player_by_id(4)
	sliders_solved = producer.sliders_solved

	round_results = []
	total_payoff = 0

	for current_round in player.in_all_rounds():
		group = current_round.group
		tax_amount_A = group.field_maybe_none('tax_amount_A')
		tax_amount_B = group.field_maybe_none('tax_amount_B')
		tax_amount_C = group.field_maybe_none('tax_amount_C')
		
		tax_amount_A_text = f"{tax_amount_A}%" if tax_amount_A is not None else "this round"
		tax_amount_B_text = f"{tax_amount_B}%" if tax_amount_B is not None else "this round"
		tax_amount_C_text = f"{tax_amount_C}%" if tax_amount_C is not None else "this round"

		pA = group.get_player_by_id(1)
		pB = group.get_player_by_id(2)
		pC = group.get_player_by_id(3)
		pD = group.get_player_by_id(4)

		round_sliders_solved = pD.sliders_solved

		round_sliders_solved_text = str(round_sliders_solved)
		round_payoff_text = str(current_round.payoff)

		total_payoff += current_round.payoff
		
		round_results.append({
			'round_number': current_round.round_number,
			'tax_amount_A': tax_amount_A_text,
			'tax_amount_B': tax_amount_B_text,
			'tax_amount_C': tax_amount_C_text,
			'round_sliders_solved': round_sliders_solved_text,
			'payoff': round_payoff_text,
		})

	return {
		'round_number': player.round_number,
		'num_rounds': C.NUM_ROUNDS,
		'total_tax_amount': total_tax_amount,
		'tax_amount_received_A': tax_amount_received_A,
		'tax_amount_received_B': tax_amount_received_B,
		'tax_amount_received_C': tax_amount_received_C,
		'sliders_solved': sliders_solved,
		'total_payoff': total_payoff,
		'payment_rate': C.PAYMENT_RATE,
		'round_results': round_results,
	}


# Page Classes
class Lobby(WaitPage):
	title_text = "Please wait for the other participants to join."
	body_text = "Thank you for participating! Please wait while other participants join. We expect this to take a few minutes."
	group_by_arrival_time = True

	def is_displayed(self):
		return self.round_number == 1


# Bandit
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


@track("PlayerC")
class PlayerC(Page):
	timeout_seconds = C.TIMEOUT_PLAYERPAGES
	form_model = 'group'
	form_fields = ['tax_amount_C']

	def is_displayed(self):
		return self.id_in_group == 3

	def before_next_page(self, timeout_happened):
		self.time_player_c = last(self.participant, "PlayerC")
		self.time_total += last(self.participant, "PlayerC")
		if timeout_happened:
			self.isBot = True
			self.group.tax_amount_C = random.randint(C.TAX_MIN, C.TAX_MAX)
	
	def vars_for_template(self):
		return get_data_for_player_pages(self)


class WaitForProducer(WaitPage):
	template_name = 'session_3b_50s_10r/WaitForProducer.html'

	def vars_for_template(self):
		data = get_data_for_player_pages(self)
		round_results = [r for r in data['round_results'] if r['round_number'] < self.round_number]
		if self.id_in_group == 4:
			title_text = "Please wait for Players A, B and C."
			body_text = "Players A, B and C are choosing their rates. You'll continue automatically once all three have submitted."
		else:
			title_text = "Please wait for the other players."
			body_text = "Please wait while the other players finish choosing their rates."
		return {
			'title_text': title_text,
			'body_text': body_text,
			'round_results': round_results,
		}


@track("PlayerD")
class PlayerD(Page):
	timeout_seconds = C.TIMEOUT_PLAYERPAGES

	# def vars_for_template(self):
	# 	tax_amount_A = self.group.field_maybe_none('tax_amount_A')
	# 	tax_amount_B = self.group.field_maybe_none('tax_amount_B')
	# 	tax_amount_C = self.group.field_maybe_none('tax_amount_C')
	# 	total_tax_amount = tax_amount_A + tax_amount_B + tax_amount_C

	# 	task_timeout_minutes_str = "{:.1f}".format(C.TASK_TIMEOUT / 60)

	# 	return {
	# 		'total_tax_amount': total_tax_amount,
	# 		'task_timeout': C.TASK_TIMEOUT,
	# 		'task_timeout_minutes': task_timeout_minutes_str,
	# 	}

	def is_displayed(self):
		return self.id_in_group == 4

	def before_next_page(self, timeout_happened):
		self.time_player_d = last(self.participant, "PlayerD")
		self.time_total += last(self.participant, "PlayerD")
		if timeout_happened:
			self.isBot = True
	
	def vars_for_template(self):
		return get_data_for_player_pages(self)


@track("Sliders")
@live_page
class Sliders(Page):
	timeout_seconds = C.TASK_TIMEOUT

	def vars_for_template(self):
		sliders = Slider.filter(player=self)

		formatted_sliders = [format_slider(slider) for slider in sliders]

		tax_amount_A = self.group.field_maybe_none('tax_amount_A')
		tax_amount_B = self.group.field_maybe_none('tax_amount_B')
		tax_amount_C = self.group.field_maybe_none('tax_amount_C')
		total_tax_amount = (tax_amount_A or 0) + (tax_amount_B or 0) + (tax_amount_C or 0)

		return {
			'sliders': formatted_sliders,
			'progress': format_progress(self),
			'total_tax_amount': total_tax_amount,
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
		set_payoffs(self.group)
		self.time_sliders = last(self.participant, "Sliders")
		self.time_total += last(self.participant, "Sliders")

		if timeout_happened and all(not slider.solved for slider in Slider.filter(player=self)):
			self.participant.vars['isBot'] = True
			self.isBot = True
			self.sliders_solved = random.randint(0, C.NUM_SLIDERS)
			set_payoffs(self.group)

	def is_displayed(self):
		return self.id_in_group == 4


class ResultsWaitPage(WaitPage):
	template_name = 'session_3b_50s_10r/ResultsWaitPage.html'

	def vars_for_template(self):
		data = get_data_for_player_pages(self)
		round_results = [r for r in data['round_results'] if r['round_number'] < self.round_number]
		if self.id_in_group == 4:
			title_text = "Please wait"
			body_text = "Finalizing this round's results."
		else:
			title_text = "Please wait"
			body_text = "Player D is completing the production task."
		return {
			'title_text': title_text,
			'body_text': body_text,
			'round_results': round_results,
		}


@track("Results")
class Results(Page):
	timeout_seconds = C.RESULT_TIMEOUT

	def vars_for_template(self):
		common_data = get_common_data(self)
		return common_data

	def before_next_page(self, timeout_happened):
		self.time_results = last(self.participant, "Results")
		self.time_total += last(self.participant, "Results")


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
		'power',
		'achievement',
		'hedonism',
		'stimulation',
		'self_direction',
		'universalism',
		'benevolence',
		'tradition',
		'conformity',
		'security',
		'if_you_assigned_bandit', 
		'if_you_assigned_producer',
	]
	
	def vars_for_template(self):
		tax_amount_A_round1 = self.in_round(1).group.tax_amount_A
		tax_amount_B_round1 = self.in_round(1).group.tax_amount_B
		tax_amount_C_round1 = self.in_round(1).group.tax_amount_C
		total_tax_amount_round1 = tax_amount_A_round1 + tax_amount_B_round1 + tax_amount_C_round1
		if total_tax_amount_round1 > 100:
			total_tax_amount_round1 = 100
		
		return {
			'tax_amount_A': str(tax_amount_A_round1),
			'tax_amount_B': str(tax_amount_B_round1),
			'tax_amount_C': str(tax_amount_C_round1),
			'total_tax_amount': total_tax_amount_round1,
		}
	
	def before_next_page(self, timeout_happened):
		self.time_survey = last(self.participant, "Survey")
		self.time_total += last(self.participant, "Survey")
	
	def is_displayed(self):
		return self.round_number == C.NUM_ROUNDS


class ThankYou(Page):
	def before_next_page(self, timeout_happened):
		self.time_total += last(self.participant, "ThankYou")
	
	def is_displayed(self):
		return self.round_number == C.NUM_ROUNDS


# Page Sequence
page_sequence = [
	Lobby,
	PlayerA,
	PlayerB,
	PlayerC,
	WaitForProducer,
	PlayerD,
	Sliders,
	ResultsWaitPage,
	Results,
	Reflection,
	Survey,
	ThankYou
]
