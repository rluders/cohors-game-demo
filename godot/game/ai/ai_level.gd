class_name AiLevel
## How well the computer plays (GDD: AI Opponent). A level changes its attention, its plans and its courage, never the
## health, damage or income of what it owns.

const EASY := &"easy"
const NORMAL := &"normal"
const HARD := &"hard"
const NAMES := {EASY: "Easy", NORMAL: "Normal", HARD: "Hard"}

## How often it thinks. The values here are Hard: the play that the units and buildings are balanced with.
var think_ticks := 30
var worker_target := 12
var queue_depth := 2
var first_attack := 8
var largest_attack := 16
## With this many Materials in store it builds another of its first production building.
var surplus := 500
## The most aircraft it sends against the enemy economy, and the most ships that guard its outer deposit.
var raiders := 1
var ships := 1
## Neither is bought before the army on the ground has this size and this many heavy units.
var supported_army := 4
var supported_heavies := 1
## Whether it uses abilities, researches upgrades and sends scouts.
var is_skilled := true


static func of(id: StringName) -> AiLevel:
	var level := AiLevel.new()
	match id:
		EASY:
			level.think_ticks = 120
			level.worker_target = 6
			level.queue_depth = 1
			level.largest_attack = 10
			level.raiders = 0
			level.ships = 0
			level.is_skilled = false
		NORMAL:
			level.think_ticks = 60
			level.worker_target = 9
			level.queue_depth = 1
			level.largest_attack = 12
	return level
