class_name GameIds
## Stable identifiers shared by data, systems and UI. Saved data and the GDD refer to them.

const MATERIALS := &"materials"
const AETHER := &"aether"
const RESOURCES: Array[StringName] = [MATERIALS, AETHER]

const DOMINION := &"dominion"
const CLANS := &"clans"
const FACTIONS: Array[StringName] = [DOMINION, CLANS]
const FACTION_NAMES := {DOMINION: "Human Dominion", CLANS: "Orc Clans"}

const PLAYER := 0
const ENEMY := 1
const TEAMS: Array[int] = [PLAYER, ENEMY]
const NEUTRAL := -1

const GROUND := &"ground"
const WATER := &"water"
const AIR := &"air"

const TICKS_PER_SECOND := 30

## Physics layers (bit values), as named in project.godot.
const LAYER_TERRAIN := 1
const LAYER_BUILDINGS := 2
const LAYER_UNITS := 4
const LAYER_RESOURCES := 8
