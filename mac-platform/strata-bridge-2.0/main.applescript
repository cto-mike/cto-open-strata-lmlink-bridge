-- StrataBridge 2.0
-- Thin menu-driven controller for the stratabridge2.0 engine (engine.sh).
-- Bridges Strata GGUF models into LM Studio via symlinks so Bionic on a
-- Windows laptop can use them over LM Link. Zero idle footprint: this
-- applet only runs while its menu is open. Never touches v1 paths.

on run
	set enginePath to (POSIX path of (path to me)) & "Contents/Resources/engine.sh"
	repeat
		set theList to {"Status", "Enable bridge", "Disable bridge", "Choose active model…", "Re-scan now", "Re-scan & re-link now", "Open linked folder", "Uninstall StrataBridge2.0…", "Quit"}
		set theChoice to choose from list theList with prompt "StrataBridge 2.0 — makes Strata-installed models appear in LM Studio so Bionic can use them over LM Link." with title "StrataBridge 2.0"
		if theChoice is false then exit repeat
		set theChoice to item 1 of theChoice
		if theChoice is "Quit" then
			exit repeat
		else if theChoice is "Status" then
			display dialog (runEngine(enginePath, "status", "")) with title "StrataBridge 2.0 — Status" buttons {"OK"} default button 1
		else if theChoice is "Enable bridge" then
			display dialog (runEngine(enginePath, "enable", "")) with title "StrataBridge 2.0" buttons {"OK"} default button 1
		else if theChoice is "Disable bridge" then
			display dialog (runEngine(enginePath, "disable", "")) with title "StrataBridge 2.0" buttons {"OK"} default button 1
		else if theChoice is "Choose active model…" then
			chooseModel(enginePath)
		else if theChoice is "Re-scan now" then
			display dialog (runEngine(enginePath, "list", "")) with title "StrataBridge 2.0 — Scan" buttons {"OK"} default button 1
		else if theChoice is "Re-scan & re-link now" then
			display dialog (runEngine(enginePath, "resync", "")) with title "StrataBridge 2.0 — Re-sync" buttons {"OK"} default button 1
		else if theChoice is "Open linked folder" then
			try
				do shell script "/usr/bin/open \"$HOME/.lmstudio/models/stratabridge2\""
			on error errMsg
				display dialog "Could not open the folder: " & errMsg with title "StrataBridge 2.0" buttons {"OK"} default button 1
			end try
		else if theChoice is "Uninstall StrataBridge2.0…" then
			uninstallApp(enginePath)
		end if
	end repeat
end run

on chooseModel(enginePath)
	set listOut to runEngine(enginePath, "list", "")
	if listOut starts with "ERROR" or listOut starts with "No eligible" then
		display dialog listOut with title "StrataBridge 2.0" buttons {"OK"} default button 1
		return
	end if
	set oldDelims to AppleScript's text item delimiters
	set AppleScript's text item delimiters to linefeed
	set famLines to paragraphs of listOut
	set AppleScript's text item delimiters to oldDelims
	if (count of famLines) is 0 then
		display dialog "No models found." with title "StrataBridge 2.0" buttons {"OK"} default button 1
		return
	end if
	set theChoice to choose from list famLines with prompt "Choose the active Strata model:" with title "StrataBridge 2.0"
	if theChoice is false then return
	set theLine to item 1 of theChoice
	-- Engine lines are "family/prefix - details": the model key (variant-aware,
	-- no spaces) is the FIRST text item split on " - ". Do not truncate further.
	set AppleScript's text item delimiters to " - "
	set modelKey to text item 1 of theLine
	set AppleScript's text item delimiters to oldDelims
	display dialog (runEngine(enginePath, "select", modelKey)) with title "StrataBridge 2.0" buttons {"OK"} default button 1
end chooseModel

on uninstallApp(enginePath)
	set confirmText to display dialog "This will:" & return & "• turn the bridge off and remove all 2.0 symlinks from LM Studio" & return & "• delete StrataBridge2.0 settings" & return & "• move StrataBridge2.0.app to the Trash" & return & return & "Your Strata models, LM Studio's own models, and the older StrataBridge (v1) are never touched." with title "Uninstall StrataBridge 2.0" buttons {"Cancel", "Uninstall"} default button 1 cancel button 1
	if button returned of confirmText is not "Uninstall" then return
	set out to runEngine(enginePath, "uninstall", "")
	set bundlePath to POSIX path of (path to me)
	set trashPath to (POSIX path of (path to home folder)) & ".Trash/"
	try
		do shell script "/bin/mv " & quoted form of bundlePath & " " & quoted form of trashPath
	on error errMsg
		display dialog ("Settings removed, but the app could not be moved to Trash: " & errMsg) with title "StrataBridge 2.0" buttons {"OK"} default button 1
		return
	end try
	display dialog (out & linefeed & "StrataBridge2.0.app moved to the Trash. Uninstall complete.") with title "StrataBridge 2.0" buttons {"OK"} default button 1
end uninstallApp

on runEngine(enginePath, cmd, argStr)
	-- Quote the command and its argument SEPARATELY (v1 bug rule: quoting the
	-- combined "select <key>" string as one word made bash pass it as a single
	-- argument, so engine.sh answered "Unknown command").
	set cmdLine to "/bin/bash " & quoted form of enginePath & " " & quoted form of cmd
	if argStr is not "" then set cmdLine to cmdLine & " " & quoted form of argStr
	try
		return do shell script cmdLine
	on error errMsg number errNum
		return "ERROR (code " & errNum & "): " & errMsg
	end try
end runEngine
