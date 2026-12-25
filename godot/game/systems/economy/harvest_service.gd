class_name HarvestService
extends RefCounted
## Host and policy of the Cohors harvest workflow (GDD: Economy). Cohors runs the cycle and moves the amounts;
## this class walks the workers and decides which node and drop-off they use.

const KIND := "harvest"
const RETRY_TICKS := 15
const NODE_SEARCH_RADIUS := 30.0

var _world: MatchWorld
var _tasks := TaskSchedulerModel.new()
var _model := HarvestModel.new()
var _tick := 0
# Worker id -> its running task id.
var _task_of := {}
# Worker id -> the ResourceNode it works on, kept after the task ends.
var _node_of := {}
# Worker id -> where that node is, for finding the next one after it is gone.
var _node_position := {}
# Worker id -> the resource it was sent for.
var _type_of := {}
# Worker id -> tick at which the current harvest step yields.
var _ready_at := {}
# Worker id -> entity it is walking to.
var _walking_to := {}
# Workers whose load does not fit in storage.
var _waiting := {}
# Workers that delivered in this tick and go back to their node.
var _delivered: Array[int] = []


func _init(world: MatchWorld) -> void:
	_world = world
	_model.configure(world.ledger.economy, self, self)
	_tasks.register_handler(KIND, _model)
	_tasks.task_event.connect(_on_task_event)


func start(worker: GameUnit, node: ResourceNode) -> bool:
	var id := worker.entity_id
	_tasks.add_owner(id)
	_remember(id, node)
	_ready_at.erase(id)
	_waiting.erase(id)
	return _submit(id, node.entity_id)


func stop(worker: GameUnit) -> void:
	var id := worker.entity_id
	_waiting.erase(id)
	_walking_to.erase(id)
	if _task_of.has(id):
		var task: int = _task_of[id]
		_task_of.erase(id)
		_tasks.cancel(task, "order")


## Drops everything known about a worker that is gone; its load is lost.
func forget(worker: GameUnit) -> void:
	stop(worker)
	var id := worker.entity_id
	_model.forget(id)
	_tasks.remove_owner(id)
	for table: Dictionary in [_node_of, _node_position, _type_of, _ready_at]:
		table.erase(id)


func is_working(worker: GameUnit) -> bool:
	return _task_of.has(worker.entity_id) or _waiting.has(worker.entity_id)


func is_waiting_for_storage(worker: GameUnit) -> bool:
	return _waiting.has(worker.entity_id)


func carried(worker: GameUnit) -> int:
	return _model.get_carried(worker.entity_id)


func carried_type(worker: GameUnit) -> StringName:
	return StringName(_model.get_carried_type(worker.entity_id))


## The node a worker last harvested, or null when it never did or the node is gone.
func last_node_of(worker: GameUnit) -> ResourceNode:
	var node: Variant = _node_of.get(worker.entity_id)
	return node if is_instance_valid(node) else null


func tick() -> void:
	_tick += 1
	_tasks.step(_tick, 1.0 / GameIds.TICKS_PER_SECOND)
	for id in _delivered:
		_model.forget(id)
		_go_back(id)
	_delivered.clear()
	if _tick % RETRY_TICKS != 0:
		return
	# Movement can end short of the goal (crowding, a new building in the way): ask again.
	for id: int in _walking_to.keys():
		var worker := _worker(id)
		var target: Node3D = _world.registry.resolve(_walking_to[id])
		if worker != null and target != null and not worker.is_moving():
			_walk(worker, target)
	for id: int in _waiting.keys():
		var worker := _worker(id)
		if worker != null and _world.ledger.room(worker.team, carried_type(worker)) > 0:
			_waiting.erase(id)
			_go_back(id)


# --- Cohors harvest host ------------------------------------------------------------------------------------

func is_alive(entity: int) -> bool:
	return _world.registry.resolve(entity) != null


func move_to(collector: int, target: int) -> bool:
	var worker := _worker(collector)
	var entity: Node3D = _world.registry.resolve(target)
	if worker == null or entity == null or not _walk(worker, entity):
		return false
	_walking_to[collector] = target
	_ready_at.erase(collector)
	return true


func in_range(collector: int, target: int, reach: float) -> bool:
	var worker := _worker(collector)
	var entity: Node3D = _world.registry.resolve(target)
	if worker == null or entity == null or NavigationService.distance_to(entity.footprint(), worker.ground()) > reach:
		return false
	if _walking_to.erase(collector):
		worker.stop()
	return true


# --- Cohors harvest policy ----------------------------------------------------------------------------------

func select_node(collector: int, carried_now: String, excluded: PackedInt64Array) -> int:
	var type: StringName = StringName(carried_now) if not carried_now.is_empty() else _type_of[collector]
	var best := EntityId.INVALID
	var best_distance := NODE_SEARCH_RADIUS
	for node in _world.resource_nodes:
		var distance: float = node.ground().distance_to(_node_position[collector])
		if node.type == type and distance <= best_distance and not excluded.has(node.entity_id) \
				and _world.ledger.economy.remaining(node.entity_id) > 0:
			best = node.entity_id
			best_distance = distance
	if EntityId.is_valid(best):
		_remember(collector, _world.registry.resolve(best))
	return best


func resource_type(_collector: int, node: int) -> String:
	var entity := _world.registry.resolve(node) as ResourceNode
	return String(entity.type) if entity != null else ""


func capacity(_collector: int) -> int:
	return _world.catalog.rules.worker_capacity


## Asked every tick while harvesting; yields one step's amount each time the step's duration has passed.
func collect_amount(collector: int, _node: int) -> int:
	var rules := _world.catalog.rules
	if not _ready_at.has(collector):
		_ready_at[collector] = _tick + roundi(rules.worker_harvest_seconds * GameIds.TICKS_PER_SECOND)
	if _tick < _ready_at[collector]:
		return 0
	_ready_at.erase(collector)
	return rules.worker_harvest_amount


func interaction_range(_collector: int, _target: int) -> float:
	return _world.catalog.rules.interaction_range


func select_drop_off(collector: int, type: String, excluded: PackedInt64Array) -> int:
	var worker := _worker(collector)
	if worker == null or _world.ledger.room(worker.team, type) <= 0:
		return EntityId.INVALID
	var best := EntityId.INVALID
	var best_distance := INF
	for building in _world.buildings:
		if building.team != worker.team or not building.is_completed or not building.data.is_drop_off \
				or excluded.has(building.entity_id):
			continue
		var distance := NavigationService.distance_to(building.footprint(), worker.ground())
		if distance < best_distance:
			best = building.entity_id
			best_distance = distance
	return best


func drop_off_stock(drop_off: int, _type: String) -> int:
	var building := _world.registry.resolve(drop_off) as GameBuilding
	return _world.ledger.stock_of(building.team) if building != null else -1


## Never: Cohors would use the same drop-off for as long as the worker lives. A new task after every delivery makes it
## ask again, so that a new drop-off near the node is used.
func should_continue(_collector: int, _deliveries: int) -> bool:
	return false


# ------------------------------------------------------------------------------------------------------------

func _go_back(id: int) -> void:
	var node := last_node_of(_worker(id))
	_submit(id, node.entity_id if node != null else EntityId.INVALID)


func _submit(worker: int, node: int) -> bool:
	var task: int = _tasks.submit(KIND, node, 0, node, worker, false)
	_task_of[worker] = task
	return true


func _remember(worker: int, node: ResourceNode) -> void:
	_node_of[worker] = node
	_node_position[worker] = node.ground()
	_type_of[worker] = node.type


func _walk(worker: GameUnit, target: Node3D) -> bool:
	var goal := _world.navigation.approach(worker.data.domain, worker.ground(), target.footprint(), UnitBrain.APPROACH_GAP)
	if goal == Vector2.INF:
		return false
	worker.go_to(goal)
	return true


func _worker(id: int) -> GameUnit:
	return _world.registry.resolve(id) as GameUnit


func _on_task_event(_sequence: int, kind: String, task: int, _task_kind: String, owner: int, _subject: int,
		_state: String, _at: int, _reason: String) -> void:
	if kind not in ["completed", "failed", "cancelled"] or _task_of.get(owner, 0) != task:
		return
	_task_of.erase(owner)
	_walking_to.erase(owner)
	var worker := _worker(owner)
	if worker != null and kind == "completed":
		_delivered.append(owner)
	elif worker != null and carried(worker) > 0 and _world.ledger.room(worker.team, carried_type(worker)) <= 0:
		_waiting[owner] = true
