shader_type spatial;
// The one material of every unit and building (AssetLook). The textures come from the model; everything the models must
// share comes from here: how lamps and fire glow, how deep the creases are, the edge light and the dust of the ground.

uniform sampler2D base : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D bumps : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable; // occlusion, roughness, metal
uniform float bump_depth = 1.0;

group_uniforms look;
/// Evens out how bright and colourful the models are among each other.
uniform float tone = 1.0;
uniform float colourfulness = 1.0;
/// 0: cyan lamps that breathe (Dominion). 1: amber fire that flickers (Clans).
uniform float is_fire = 0.0;
uniform float glow = 1.5;
uniform vec3 edge_light : source_color = vec3(0.62, 0.74, 0.95);
uniform float edge_strength = 0.16;
uniform vec3 dust_colour : source_color = vec3(0.478, 0.376, 0.278);
uniform float dust = 0.45;
uniform float dust_height = 0.7;

group_uniforms wings;
/// Side and height of the shoulder, how far out the wing moves fully (metres), and how high it is held (radians).
/// All zero: no wings.
uniform vec4 wings = vec4(0.0);
uniform float wing_beat = 0.5;
group_uniforms legs;
/// Four legs: how far from the middle they begin, height of the hip, length of a step, how high a foot is lifted
/// (all metres). All zero: no legs.
uniform vec4 legs = vec4(0.0);
/// From UnitMotion. Wings: where in the beat they are, and how hard they work. Legs: metres walked, and 0 (stands) to 1.
instance uniform vec2 gait = vec2(0.0, 0.0);

varying vec3 place;

void vertex() {
	if (wings.x > 0.0) {
		float out_there = abs(VERTEX.x);
		float side = sign(VERTEX.x);
		float share = smoothstep(wings.x, wings.z, out_there);
		// The tips follow later than the shoulders.
		float angle = share * (wings.w + wing_beat * gait.y * sin(gait.x - 0.9 * max(0.0, out_there - wings.x))) * side;
		mat2 turn = mat2(vec2(cos(angle), sin(angle)), vec2(-sin(angle), cos(angle)));
		vec2 shoulder = vec2(wings.x * side, wings.y);
		VERTEX.xy = shoulder + turn * (VERTEX.xy - shoulder);
		NORMAL.xy = turn * NORMAL.xy;
		TANGENT.xy = turn * TANGENT.xy;
		BINORMAL.xy = turn * BINORMAL.xy;
	}
	if (legs.x > 0.0) {
		float leg = smoothstep(legs.y, legs.y * 0.35, VERTEX.y) * smoothstep(legs.x * 0.8, legs.x * 1.4, abs(VERTEX.x));
		// One foot after the other: hind left, front left, hind right, front right. Each stands for three quarters of the
		// time, and then moves back exactly as fast as the body moves on.
		float turn_of = (VERTEX.x > 0.0 ? 0.0 : 0.5) + (VERTEX.z > 0.0 ? 0.75 : 0.0);
		float cycle = gait.x * 0.75 / legs.z;
		float part = fract(cycle + turn_of);
		float swing = max(0.0, (part - 0.75) * 4.0);
		float reach = part < 0.75 ? 0.5 - part / 0.75 : smoothstep(0.0, 1.0, swing) - 0.5;
		VERTEX.z += leg * gait.y * reach * legs.z;
		VERTEX.y += leg * gait.y * sin(swing * PI) * legs.w;
		// The body sinks a little with every step.
		VERTEX.y += (1.0 - leg) * gait.y * 0.035 * sin(cycle * TAU * 4.0);
		VERTEX.x += (1.0 - leg) * gait.y * 0.05 * sin(cycle * TAU);
	}
	place = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise(vec2 p) {
	vec2 cell = floor(p);
	vec2 f = smoothstep(0.0, 1.0, fract(p));
	return mix(mix(hash(cell), hash(cell + vec2(1, 0)), f.x), mix(hash(cell + vec2(0, 1)), hash(cell + vec2(1, 1)), f.x), f.y);
}

void fragment() {
	vec3 colour = texture(base, UV).rgb;
	vec3 surface = texture(orm, UV).rgb;
	// Lamps are found by their colour, so a model needs no extra map: nothing else is this pure in these hues.
	float cyan = smoothstep(0.16, 0.4, min(colour.g, colour.b) - colour.r);
	float amber = smoothstep(0.4, 0.62, colour.r - colour.b) * smoothstep(0.09, 0.2, colour.g)
			* smoothstep(0.36, 0.16, colour.b / max(colour.r, 0.001)); // bone and leather are paler
	float lamp = mix(cyan, amber, is_fire);

	float grey = dot(colour, vec3(0.2126, 0.7152, 0.0722));
	vec3 paint = max(mix(vec3(grey), colour, colourfulness) * tone, vec3(0.0));
	float dirt = dust * (1.0 - smoothstep(0.0, dust_height, place.y)) * (0.45 + 0.55 * noise(place.xz * 5.0 + place.y * 3.0));
	paint = mix(paint, dust_colour * (0.5 + grey), dirt * (1.0 - lamp));

	float phase = hash(floor(NODE_POSITION_WORLD.xz)) * 20.0;
	float breath = 0.9 + 0.1 * sin(TIME * 1.6 + phase);
	float flicker = 0.7 + 0.6 * noise(vec2(TIME * 5.0 + phase, place.y * 2.0 - TIME * 2.5));
	vec3 light = colour * mix(vec3(1.0), vec3(1.15, 0.72, 0.45), is_fire) * lamp * glow * mix(breath, flicker, is_fire);

	NORMAL_MAP = texture(bumps, UV).rgb;
	NORMAL_MAP_DEPTH = bump_depth;
	ALBEDO = paint * (1.0 - 0.6 * lamp);
	AO = surface.r;
	AO_LIGHT_AFFECT = 0.4;
	ROUGHNESS = clamp(surface.g + dirt * 0.3, 0.05, 1.0);
	METALLIC = surface.b * (1.0 - dirt) * 0.55; // full metal shows only its surroundings, and here that is a dark sky
	float edge = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	EMISSION = light + edge_light * edge * edge_strength * surface.r * (0.35 + paint);
}
