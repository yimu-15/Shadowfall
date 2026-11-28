extends TileMapLayer

# Original procedural tile texture; no third-party art.
func build(seed_value: int, columns: int = 30, rows: int = 17, polished: bool = false) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var image := Image.create(64, 16, false, Image.FORMAT_RGBA8)
	var base := [Color("283936"), Color("2c3e37"), Color("293731"), Color("20312e")]
	for tile in range(4):
		for y in range(16):
			for x in range(16):
				var variation := rng.randf_range(-0.025, 0.025)
				var c: Color = base[tile]
				image.set_pixel(tile * 16 + x, y, Color(c.r + variation, c.g + variation, c.b + variation))
		for k in range(9):
			var pos := Vector2i(tile * 16 + rng.randi_range(1, 14), rng.randi_range(1, 14))
			image.set_pixelv(pos, Color("405346") if tile != 3 else Color("47534a"))
	if polished:
		for tile in range(4):
			for k in range(5):
				var x := 2 + (tile * 5 + k * 7) % 12
				var y := 3 + (tile * 7 + k * 5) % 11
				var tint := Color("526449") if tile != 3 else Color("6b6554")
				image.set_pixel(tile*16+x,y,tint)
				image.set_pixel(tile*16+x-1,y+1,tint.darkened(0.28))
				image.set_pixel(tile*16+x+1,y+1,tint.darkened(0.18))
	var atlas := TileSetAtlasSource.new()
	atlas.texture = ImageTexture.create_from_image(image)
	atlas.texture_region_size = Vector2i(16, 16)
	for tile in range(4):
		atlas.create_tile(Vector2i(tile, 0))
	var tiles := TileSet.new()
	tiles.tile_size = Vector2i(16, 16)
	var source_id := tiles.add_source(atlas)
	tile_set = tiles
	for y in range(rows):
		for x in range(columns):
			var edge := x == 0 or x == columns - 1 or y < 3 or y >= rows - 1
			var tile := 3 if edge else rng.randi_range(0, 2)
			set_cell(Vector2i(x, y), source_id, Vector2i(tile, 0))
