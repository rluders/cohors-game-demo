shader_type spatial;
// The whole battlefield floor, land and water. `mask` comes from MapView: red is the distance to the shore
// (above 0.5 on land), green the closeness to a ridge, blue the wear around bases, deposits and the Rift Site.

const float SHORE_RANGE = 16.0;

uniform sampler2D mask : filter_linear, repeat_disable;
uniform sampler2D noise : filter_linear_mipmap, repeat_enable;
uniform sampler2D dirt : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D dirt_rocks : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D grass : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D gravel : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D sand : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D shallows : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D water : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec2 map_size;

varying vec2 ground;

void vertex() {
	ground = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
}

// Two rotated copies at different scales, mixed by noise, so that the repeat does not show.
vec3 spread(sampler2D image, vec2 at, float metres, float mixing) {
	vec3 first = texture(image, at / metres).rgb;
	vec3 second = texture(image, mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * at / (metres * 1.37) + 0.37).rgb;
	return mix(first, second, smoothstep(0.35, 0.65, mixing));
}

void fragment() {
	vec3 data = texture(mask, ground / map_size).rgb;
	float broad = texture(noise, ground / 90.0).r;
	float fine = texture(noise, ground / 17.0 + 0.4).r;
	float shore = (data.r - 0.5) * SHORE_RANGE + (fine - 0.5) * 2.2;

	vec3 land = mix(spread(dirt, ground, 9.0, fine), spread(dirt_rocks, ground, 9.0, broad), smoothstep(0.5, 0.7, fine) * 0.8);
	float green = smoothstep(0.46, 0.6, broad * 0.7 + fine * 0.3) * (1.0 - data.b);
	land = mix(land, spread(grass, ground, 8.0, fine), green * 0.9);
	land = mix(land, spread(gravel, ground, 7.0, broad), smoothstep(0.35, 0.8, data.g + (fine - 0.5) * 0.7));
	land = mix(land, spread(sand, ground, 9.0, fine), smoothstep(4.0, 1.2, shore + (broad - 0.5) * 3.0));
	land *= mix(0.86, 1.1, broad);
	// Wet edge.
	land *= mix(0.6, 1.0, smoothstep(0.0, 0.9, shore));

	vec2 drift = vec2(TIME * 0.05, TIME * 0.03);
	vec3 deep = mix(texture(water, ground / 11.0 + drift).rgb, texture(water, ground.yx / 17.0 - drift).rgb, 0.45);
	vec3 shallow = texture(shallows, ground / 10.0 + sin(TIME * 0.6 + ground.yx) * 0.004).rgb;
	vec3 sea = mix(shallow, deep, smoothstep(-0.5, -6.0, shore));
	float wave = shore + 0.35 * sin(TIME * 0.8 + broad * 20.0);
	float foam = smoothstep(-1.1, -0.15, wave) * smoothstep(0.35, 0.65, texture(noise, ground / 6.0 + drift * 0.6).r + 0.18);
	sea = mix(sea, vec3(0.82, 0.9, 0.9), foam * 0.7);

	float is_land = smoothstep(-0.12, 0.12, shore);
	ALBEDO = mix(sea, land, is_land);
	ROUGHNESS = mix(0.4, 0.95, is_land);
	SPECULAR = mix(0.5, 0.2, is_land);
}
