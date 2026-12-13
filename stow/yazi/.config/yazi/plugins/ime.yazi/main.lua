-- Switch the input method to the inactive (English) state via fcitx5.
-- Used by the keymaps that return to Yazi's normal interface.
return {
	entry = function()
		Command("fcitx5-remote"):arg("-c"):status()
	end,
}
