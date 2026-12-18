-- Strata Bridge
-- Menu-driven controller for the strata-bridge engine.
-- Engine mode (recommended): Strata IS the inference engine. A bridge backend
-- registered in LM Studio forwards requests to the running Strata server, so
-- Bionic can use Strata models over LM Link at Strata's native speed.
-- Legacy mode (symlinks) is kept for proxy fallback: LM Studio's own llama.cpp
-- serves the weights, zero resident processes when idle.

on run
	set enginePath to (POSIX path of (path to me)) & "Contents/Resources/engine.sh"
	repeat
		set theList to {"Status", "Enable — Strata engine (recommended)", "Disable engine mode", "Start Strata server…", "Choose Strata model…", "Re-sync entries", "Enable — legacy symlinks", "Disable legacy symlinks", "Open linked folder", "Uninstall Strata Bridge…", "Quit"}
		set theChoice to choose from list theList with prompt "Strata Bridge — engine mode: Strata is the inference engine; LM Studio (and Bionic over LM Link) talk to it through the bridge." with title "Strata Bridge"
		if theChoice is false then exit repeat
		set theChoice to item 1 of theChoice
		if theChoice is "Quit" then
			exit repeat
		else if theChoice is "Status" then
			display dialog (runEngine(enginePath, "engine-status", "")) with title "Strata Bridge — Status" buttons {"OK"} default button 1
		else if theChoice is "Enable — Strata engine (recommended)" then
			display dialog (runEngine(enginePath, "engine-enable", "")) with title "Strata Bridge — Engine Mode" buttons {"OK"} default button 1
		else if theChoice is "Disable engine mode" then
			display dialog (runEngine(enginePath, "engine-disable", "")) with title "Strata Bridge" buttons {"OK"} default button 1
		else if theChoice is "Start Strata server…" then
			chooseEngineModel(enginePath, "engine-start", "Start the headless Strata server for:")
		else if theChoice is "Choose Strata model…" then
			chooseEngineModel(enginePath, "engine-enable", "Choose the Strata model to bridge:")
		else if theChoice is "Re-sync entries" then
			display dialog (runEngine(enginePath, "engine-resync", "")) with title "Strata Bridge — Re-sync" buttons {"OK"} default button 1
		else if theChoice is "Enable — legacy symlinks" then
			display dialog (runEngine(enginePath, "enable", "")) with title "Strata Bridge (legacy)" buttons {"OK"} default button 1
		else if theChoice is "Disable legacy symlinks" then
			display dialog (runEngine(enginePath, "disable", "")) with title "Strata Bridge (legacy)" buttons {"OK"} default button 1
		else if theChoice is "Open linked folder" then
			try
				do shell script "/usr/bin/open \"$HOME/.lmstudio/models/strata-bridge\""
			on error errMsg
				display dialog "Could not open the folder: " & errMsg with title "Strata Bridge" buttons {"OK"} default button 1
			end try
		else if theChoice is "Uninstall Strata Bridge…" then
			uninstallApp(enginePath)
		end if
	end repeat
end run

-- Engine-mode model picker: engine-list lines are "name - details"; the model
-- name is the first text item (names never contain spaces).
on chooseEngineModel(enginePath, cmd, promptText)
	set listOut to runEngine(enginePath, "engine-list", "")
	if listOut starts with "ERR" or listOut starts with "No Strata" then
		display dialog listOut with title "Strata Bridge" buttons {"OK"} default button 1
		return
	end if
	set oldDelims to AppleScript's text item delimiters
	set AppleScript's text item delimiters to linefeed
	set modelLines to paragraphs of listOut
	set AppleScript's text item delimiters to oldDelims
	if (count of modelLines) is 0 then
		display dialog "No Strata models found." with title "Strata Bridge" buttons {"OK"} default button 1
		return
	end if
	set theChoice to choose from list modelLines with prompt promptText with title "Strata Bridge"
	if theChoice is false then return
	set theLine to item 1 of theChoice
	set AppleScript's text item delimiters to " - "
	set modelName to text item 1 of theLine
	set AppleScript's text item delimiters to oldDelims
	display dialog (runEngine(enginePath, cmd, modelName)) with title "Strata Bridge" buttons {"OK"} default button 1
end chooseEngineModel

on uninstallApp(enginePath)
	set confirmText to display dialog "This will:" & return & "• remove the Strata bridge backend from LM Studio (engine mode)" & return & "• turn the bridge off and remove all bridge symlinks (legacy mode)" & return & "• delete Strata Bridge settings" & return & "• move StrataBridge.app to the Trash" & return & return & "Your Strata models and LM Studio's own models are never touched." with title "Uninstall Strata Bridge" buttons {"Cancel", "Uninstall"} default button 1 cancel button 1
	if button returned of confirmText is not "Uninstall" then return
	set out to runEngine(enginePath, "engine-uninstall", "")
	set out to out & linefeed & runEngine(enginePath, "uninstall", "")
	set bundlePath to POSIX path of (path to me)
	set trashPath to (POSIX path of (path to home folder)) & ".Trash/"
	try
		do shell script "/bin/mv " & quoted form of bundlePath & " " & quoted form of trashPath
	on error errMsg
		display dialog ("Settings removed, but the app could not be moved to Trash: " & errMsg) with title "Strata Bridge" buttons {"OK"} default button 1
		return
	end try
	display dialog (out & linefeed & "StrataBridge.app moved to the Trash. Uninstall complete.") with title "Strata Bridge" buttons {"OK"} default button 1
end uninstallApp

on runEngine(enginePath, cmd, argStr)
	-- Quote the command and its argument SEPARATELY. (Bug fixed 2026-12-15:
	-- quoting the combined "select <key>" string as one word made bash pass
	-- it as a single argument, so engine.sh answered "Unknown command".)
	set cmdLine to "/bin/bash " & quoted form of enginePath & " " & quoted form of cmd
	if argStr is not "" then set cmdLine to cmdLine & " " & quoted form of argStr
	try
		return do shell script cmdLine
	on error errMsg number errNum
		return "ERROR (code " & errNum & "): " & errMsg
	end try
end runEngine