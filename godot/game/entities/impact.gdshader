shader_type spatial;
// VFX-IMP-01: every impact in the game, each a quad of one MultiMesh that faces the camera. INSTANCE_CUSTOM holds the
// shape, the start time, a random number and the duration. The Z axis of the instance is the way the hit was going.
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled, blend_premul_alpha, fog_disabled;

const int KINETIC = 0;
const int PIERCING = 1;
const int EXPLOSIVE = 2;
const int SIEGE = 3;
const int MELEE = 4;
const int AETHER = 5;
const int DEFLECTED = 6;

uniform float now;

varying flat vec4 hit;
varying flat vec2 way;

void vertex() {
	hit = INSTANCE_CUSTOM;
	vec3 direction = mat3(VIEW_MATRIX) * normalize(MODEL_MATRIX[2].xyz);
	way = length(direction.xy) > 0.05 ? normalize(direction.xy) : vec2(1.0, 0.0);
	float size = length(MODEL_MATRIX[0].xyz);
	if (now - hit.y > hit.w) {
		size = 0.0;
	}
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0] * size, INV_VIEW_MATRIX[1] * size, INV_VIEW_MATRIX[2] * size, MODEL_MATRIX[3]);
}

float hash(float n) {
	return fract(sin(n * 91.345 + hit.z * 47.13) * 43758.5453);
}

float noise(vec2 p) {
	vec2 cell = floor(p);
	vec2 f = smoothstep(0.0, 1.0, fract(p));
	float a = hash(cell.x + cell.y * 57.0);
	float b = hash(cell.x + 1.0 + cell.y * 57.0);
	float c = hash(cell.x + (cell.y + 1.0) * 57.0);
	float d = hash(cell.x + 1.0 + (cell.y + 1.0) * 57.0);
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// Streaks that fly apart inside `spread` radians around the X axis.
float sparks(vec2 p, float t, int count, float spread, float width) {
	float sum = 0.0;
	for (int i = 0; i < count; i++) {
		float angle = (hash(float(i)) - 0.5) * spread;
		float reach = 0.45 + 0.5 * hash(float(i) + 20.0);
		vec2 along = vec2(cos(angle), sin(angle));
		float head = reach * (1.0 - pow(1.0 - t, 3.0));
		float tail = head * mix(0.2, 0.85, t);
		float x = dot(p, along);
		float y = abs(dot(p, vec2(-along.y, along.x)));
		float inside = smoothstep(tail - 0.02, tail + 0.05, x) * (1.0 - smoothstep(head - 0.02, head, x));
		sum += inside * (1.0 - smoothstep(0.0, width * (1.0 - t * 0.6), y));
	}
	return min(sum, 1.5);
}

float ring(float r, float radius, float width) {
	return 1.0 - smoothstep(0.0, width, abs(r - radius));
}

float glow(float r, float radius) {
	return pow(max(0.0, 1.0 - r / radius), 2.0);
}

void fragment() {
	float t = clamp((now - hit.y) / hit.w, 0.0, 1.0);
	vec2 screen = (UV - 0.5) * vec2(2.0, -2.0);
	// `p` has the way of the hit to the right.
	vec2 p = vec2(dot(screen, way), dot(screen, vec2(-way.y, way.x)));
	float r = length(p);
	float fade = 1.0 - t * t;
	float flash = 1.0 - smoothstep(0.0, 0.3, t);
	vec3 light = vec3(0.0);
	vec4 dust = vec4(0.0);
	int shape = int(hit.x + 0.5);
	if (shape == KINETIC) {
		// Sparks to all sides.
		light = vec3(1.0, 0.72, 0.3) * 2.2 * sparks(p, t, 7, TAU, 0.05) * fade + vec3(1.0, 0.9, 0.6) * glow(r, 0.35) * flash * 2.0;
	} else if (shape == PIERCING) {
		// A needle through the target and a narrow spray behind it.
		float needle = (1.0 - smoothstep(0.0, 0.05 * (1.0 - t), abs(p.y))) * (1.0 - smoothstep(0.3, 0.95, abs(p.x)));
		light = vec3(0.92, 0.96, 1.0) * (needle * flash * 3.0 + sparks(p, t, 6, 0.7, 0.045) * fade * 2.0);
		vec2 squeezed = vec2(p.x * 2.6, p.y);
		light += vec3(0.8, 0.88, 1.0) * ring(length(squeezed), 0.2 + t * 0.6, 0.09) * fade * 0.8;
	} else if (shape == EXPLOSIVE) {
		// A small ball of fire with a torn edge.
		float torn = noise(p * 4.0 + 9.0) * 0.6 + noise(p * 9.0 + 30.0) * 0.4;
		float edge = 0.4 + 0.5 * sqrt(t) - 0.5 * torn;
		float body = 1.0 - smoothstep(edge - 0.2, edge, r);
		float heat = clamp(1.3 - r / max(edge, 0.01) * 0.9 - t * 1.3 + torn * 0.4, 0.0, 1.0);
		light = mix(vec3(0.7, 0.1, 0.02), vec3(1.0, 0.75, 0.3), heat) * body * heat * 2.6;
		dust = vec4(vec3(0.09, 0.08, 0.07), body * (1.0 - heat) * (1.0 - t) * 1.1);
		light += vec3(1.0, 0.6, 0.25) * sparks(p, t, 6, TAU, 0.035) * fade * 1.6;
	} else if (shape == SIEGE) {
		// Lumps thrown up, over a wide, low cloud.
		float cloud = 1.0 - smoothstep(0.35 + 0.5 * t, 0.55 + 0.5 * t, length(screen * vec2(1.0, 1.9) + vec2(0.0, 0.5)) + 0.45 * noise(screen * 4.0 + 3.0));
		dust = vec4(vec3(0.72, 0.6, 0.44), cloud * (1.0 - t) * (0.7 + 0.5 * noise(screen * 6.0)));
		for (int i = 0; i < 7; i++) {
			float speed = (hash(float(i)) - 0.5) * 1.7;
			vec2 at = vec2(speed * t, -0.35 + (1.5 + hash(float(i) + 9.0)) * t - 2.4 * t * t);
			float lump = 1.0 - smoothstep(0.06, 0.1, length((screen - at) * (0.8 + 0.6 * hash(float(i) + 4.0))));
			dust = mix(dust, vec4(vec3(0.12, 0.09, 0.07), 1.0), lump * (1.0 - smoothstep(0.75, 1.0, t)));
		}
		light = vec3(1.0, 0.7, 0.35) * glow(length(screen + vec2(0.0, 0.3)), 0.6) * flash * 1.5;
	} else if (shape == MELEE) {
		// The path of the blade: a crescent that sweeps past.
		vec2 tilted = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * p + vec2(0.35, 0.0);
		float angle = atan(tilted.y, tilted.x);
		float head = mix(-1.3, 1.5, 1.0 - pow(1.0 - min(1.0, t * 1.8), 2.0));
		float along = smoothstep(head - 1.5, head, angle) * (1.0 - smoothstep(head, head + 0.12, angle));
		float width = 0.16 * along;
		light = vec3(1.0, 0.93, 0.8) * ring(length(tilted), 0.78, max(width, 0.001)) * along * fade * 2.4;
	} else if (shape == AETHER) {
		// A star of four points in a diamond: a shape nothing else has.
		float star = max(0.0, 1.0 - (sqrt(abs(screen.x)) + sqrt(abs(screen.y))) / (0.95 - 0.35 * t));
		float diamond = ring(abs(screen.x) + abs(screen.y), 0.15 + 0.75 * sqrt(t), 0.07);
		light = vec3(0.2, 0.9, 1.0) * (star * 5.0 * fade + diamond * fade * 1.6) + vec3(0.8, 1.0, 1.0) * glow(r, 0.3) * flash * 2.0;
	} else {
		// The armor throws the hit back: a short plate across the way and sparks towards the shooter.
		float plate = (1.0 - smoothstep(0.02, 0.07, abs(p.x + 0.1 + p.y * p.y * 0.35))) * (1.0 - smoothstep(0.3, 0.62, abs(p.y)));
		light = vec3(0.8, 0.84, 0.9) * plate * (1.0 - smoothstep(0.0, 0.7, t)) * 1.5 + vec3(1.0, 0.86, 0.6) * sparks(vec2(-p.x, p.y), t, 4, 2.0, 0.035) * fade * 1.5;
	}
	float edge = 1.0 - smoothstep(0.9, 1.0, max(abs(screen.x), abs(screen.y)));
	ALBEDO = (light + dust.rgb * dust.a) * edge;
	ALPHA = clamp(dust.a, 0.0, 1.0) * edge;
}
