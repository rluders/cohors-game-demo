extends SceneTree

# Fails the CI build unless the pinned Cohors native GDExtension is loaded, so release packages
# never silently fall back to the managed C# kernels.
func _initialize() -> void:
	if not ClassDB.class_exists("CohorsNative"):
		push_error("cohors_native GDExtension is not loaded")
		quit(1)
		return
	print("Native Cohors GDExtension loaded")
	quit(0)
