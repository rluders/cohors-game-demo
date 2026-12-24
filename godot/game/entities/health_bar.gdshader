shader_type spatial;
render_mode unshaded, depth_test_disabled, shadows_disabled;

instance uniform float ratio = 1.0;
instance uniform vec4 fill : source_color = vec4(0.4, 0.9, 0.45, 1.0);

void vertex() {
	// Faces the camera and keeps the size of the quad.
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
}

void fragment() {
	ALBEDO = UV.x <= ratio ? fill.rgb : vec3(0.08);
	ALPHA = 0.9;
}
