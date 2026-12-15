-- Add CV Line: say what it is and when; the app suggests the section and the place by date,
-- and the line in its neighbours' pattern; a preview shows it among its neighbours (and, if you
-- like, as the PDF) before anything is saved. Every step has Back. Approve saves it in the CV,
-- typst/cv.yml, and remakes outputs/typst/cv.pdf; the earlier cv.yml is kept in typst/.earlier/.
-- "Other" (no date) puts the line at the end of Works in progress.
-- More… offers the step-by-step form and Remove a line (with the same preview and Approve).
-- Built into ~/Applications by ../04-make-app.sh, which fills in the CV folder. The app works on the
-- Typst CV (cvtool typst …); the Word CV in inputs/ is left alone. Previews go to outputs/typst/.preview/.

property toolRoot : "__ROOT__"
property cvFolder : toolRoot & "/typst"
property outFolder : toolRoot & "/outputs"
property dataFile : cvFolder & "/cv.yml"
property pdfFile : outFolder & "/typst/cv.pdf"
property appTitle : "Add CV Line"

on cv(args)
	set cmd to "cd " & quoted form of toolRoot & " && export LANG=en_US.UTF-8 PYTHONPATH=tool && .venv/bin/python -m cvtool typst " & args & " --cv " & quoted form of dataFile & " 2>&1"
	return do shell script cmd
end cv

on cut(t, n)
	if (count of t) > n then return (text 1 thru n of t) & "…"
	return t
end cut

on field(rows, key)
	repeat with p in rows
		set p to contents of p
		if p starts with (key & ": ") then return text ((count of key) + 3) thru -1 of p
		if p is (key & ":") then return ""
	end repeat
	return ""
end field

on run
	activate
	set whatText to ""
	set dateText to ""
	set sectionName to ""
	set afterIndex to -1
	set afterLine to ""
	set newLine to ""
	set via to "suggestion"
	set stepNo to 1
	repeat
		if stepNo is 1 then
			-- 1. What is it?
			set answer to display dialog "What is it? A few words, as it should read on the CV." & return & return & "For example:  Course: Secularization and its Discontents" & return & "A word like course, article, talk or grant helps place it." default answer whatText buttons {"Cancel", "More…", "Next"} default button 3 cancel button 1 with title appTitle
			if button returned of answer is "More…" then
				set whatText to text returned of answer
				set picked to choose from list {"Add a line step by step", "Remove a line"} with title appTitle with prompt "What would you like to do?" default items {"Remove a line"} OK button name "Next" cancel button name "Back"
				if picked is not false then
					if item 1 of picked is "Remove a line" then
						if removeLine() then return
					else
						set picked to stepByStep(sectionName, afterIndex, newLine)
						if picked is not false then
							set {sectionName, afterIndex, newLine} to picked
							set via to "form"
							set stepNo to 4
						end if
					end if
				end if
			else
				set whatText to text returned of answer
				if whatText is not "" then set stepNo to 2
			end if

		else if stepNo is 2 then
			-- 2. When?
			if dateText is "Other" then set dateText to ""
			set answer to display dialog "When?" & return & return & "For example:  Summer 2027,  March 2027,  2027-28  or  2027" & return & return & "No date, such as an article you are still writing? Click Other: it goes at the end of Works in progress, without a date." default answer dateText buttons {"Back", "Other", "Next"} default button 3 with title appTitle
			if button returned of answer is "Back" then
				set stepNo to 1
			else
				if button returned of answer is "Other" or text returned of answer is "" then
					set dateText to "Other"
				else
					set dateText to text returned of answer
				end if
				try
					set proposal to paragraphs of cv("suggest " & quoted form of whatText & " --date " & quoted form of dateText)
					set sectionName to field(proposal, "section")
					set afterIndex to (field(proposal, "after")) as integer
					set newLine to field(proposal, "text")
					set afterLine to field(proposal, "after-line")
					set via to "suggestion"
					set stepNo to 3
				on error msg
					display dialog msg buttons {"Back"} default button 1 with title appTitle with icon caution
				end try
			end if

		else if stepNo is 3 then
			-- 3. The suggestion; the line can be edited here.
			if dateText is "Other" then
				set why to "Suggested place (no date: end of Works in progress):"
			else
				set why to "Suggested place, by date:"
			end if
			set answer to display dialog why & return & return & "Section:  " & sectionName & return & "After:  " & cut(afterLine, 90) & return & return & "The new line (you can change it here):" default answer newLine buttons {"Back", "Change place…", "Next"} default button 3 with title appTitle
			set newLine to text returned of answer
			if button returned of answer is "Back" then
				set stepNo to 2
			else if button returned of answer is "Change place…" then
				set picked to stepByStep(sectionName, afterIndex, newLine)
				if picked is not false then
					set {sectionName, afterIndex, newLine} to picked
					set via to "form"
					set stepNo to 4
				end if
			else
				set stepNo to 4
			end if

		else if stepNo is 4 then
			-- 4. Preview: the line among its neighbours, and the PDF if wanted. Nothing is saved yet.
			set shown to false
			try
				set shown to paragraphs of cv("add --preview --out " & quoted form of outFolder & " --section " & quoted form of sectionName & " --after " & afterIndex & " --text " & quoted form of newLine)
			on error msg
				display dialog msg buttons {"Back"} default button 1 with title appTitle with icon caution
			end try
			set choice to "Back"
			if shown is not false then
				set nearby to ""
				set previewFile to ""
				set pageNo to ""
				repeat with p in shown
					set p to contents of p
					if p starts with "ctx: " then set nearby to nearby & return & cut(text 6 thru -1 of p, 100)
					if p starts with "wrote " then set previewFile to text 7 thru -1 of p
					if p starts with "page: " then set pageNo to ", page " & text 7 thru -1 of p
				end repeat
				repeat
					set choice to button returned of (display dialog "Preview — " & sectionName & pageNo & ":" & return & nearby & return & return & "Nothing changes until you click Approve. Approve saves it in your CV and remakes the PDF." buttons {"Back", "See the PDF", "Approve"} default button 3 with title appTitle)
					if choice is "See the PDF" then
						do shell script "cd " & quoted form of toolRoot & " && open " & quoted form of previewFile
					else
						exit repeat
					end if
				end repeat
			end if
			if choice is "Approve" then
				approveLine(sectionName, afterIndex, newLine)
				return
			else if via is "form" then
				-- back into the form, at its last screen's values
				set picked to stepByStep(sectionName, afterIndex, newLine)
				if picked is false then
					if whatText is "" then
						set stepNo to 1
					else
						set stepNo to 3
					end if
				else
					set {sectionName, afterIndex, newLine} to picked
				end if
			else
				set stepNo to 3
			end if
		end if
	end repeat
end run

-- The form: section, the line it follows, the text. Back on its first screen returns false.
on stepByStep(sectionName, afterIndex, newLine)
	try
		set sectionNames to paragraphs of cv("sections")
	on error msg
		display dialog "The CV data could not be read:" & return & return & msg buttons {"OK"} default button 1 with title appTitle with icon caution
		return false
	end try
	set formStep to 1
	repeat
		if formStep is 1 then
			if sectionName is "" or sectionName is not in sectionNames then set sectionName to item 1 of sectionNames
			set picked to choose from list sectionNames with title appTitle with prompt "Which section does the new line go in?" default items {sectionName} OK button name "Next" cancel button name "Back"
			if picked is false then return false
			if item 1 of picked is not sectionName then set afterIndex to -1
			set sectionName to item 1 of picked
			set formStep to 2

		else if formStep is 2 then
			set entryLines to paragraphs of cv("entries " & quoted form of sectionName)
			set choices to {"⤒  At the top of the section"}
			repeat with i from 1 to count of entryLines
				set end of choices to (i as text) & ".  " & cut(item i of entryLines, 110)
			end repeat
			if afterIndex < 0 or afterIndex > (count of entryLines) then set afterIndex to 1
			set picked to choose from list choices with title appTitle with prompt "The new line goes after:" default items {item (afterIndex + 1) of choices} OK button name "Next" cancel button name "Back"
			if picked is false then
				set formStep to 1
			else
				repeat with i from 1 to count of choices
					if item i of choices is item 1 of picked then set afterIndex to i - 1
				end repeat
				set formStep to 3
			end if

		else
			if afterIndex is 0 then
				set example to item 1 of entryLines
			else
				set example to item afterIndex of entryLines
			end if
			if newLine is "" then
				set askText to "Type the new line. This is the line it follows; change it into the new one."
				set typed to example
			else
				set askText to "The new line. It goes after:" & return & cut(example, 110)
				set typed to newLine
			end if
			set answer to display dialog askText & return & return & "Put  |  between the text and the date. Start with  |  for a line indented under the one above. *word* makes italic, **word** bold." default answer typed buttons {"Back", "Next"} default button 2 with title appTitle
			if button returned of answer is "Back" then
				set newLine to text returned of answer
				set formStep to 2
			else if text returned of answer is example or text returned of answer is "" then
				display dialog "The line is empty or the same as the one above it; change it first." buttons {"OK"} default button 1 with title appTitle
			else
				return {sectionName, afterIndex, text returned of answer}
			end if
		end if
	end repeat
end stepByStep

on approveLine(sectionName, afterIndex, newLine)
	try
		set outText to cv("add --approve --out " & quoted form of outFolder & " --section " & quoted form of sectionName & " --after " & afterIndex & " --text " & quoted form of newLine)
	on error msg
		display dialog "Nothing was changed:" & return & return & msg buttons {"OK"} default button 1 with title appTitle with icon caution
		return
	end try
	set newFile to ""
	repeat with p in paragraphs of outText
		set p to contents of p
		if p starts with "approved " then set newFile to text 10 thru -1 of p
	end repeat
	if newFile is "" then
		display dialog outText buttons {"OK"} default button 1 with title appTitle with icon caution
		return
	end if
	set fileName to do shell script "basename " & quoted form of newFile
	set choice to button returned of (display dialog "Approved. Added to " & sectionName & ":" & return & newLine & return & return & "Saved in " & dataFile & return & "The PDF is  " & fileName & "  in " & outFolder & "/typst" & return & "The earlier cv.yml is kept in " & cvFolder & "/.earlier" buttons {"Open the PDF", "Done"} default button 2 with title appTitle)
	if choice is "Open the PDF" then do shell script "cd " & quoted form of toolRoot & " && open " & quoted form of newFile
end approveLine

-- Remove a line: section, line (a talk or grant goes with the lines under it), preview, Approve.
-- Returns true when a removal was approved, false to go back to the first screen.
on removeLine()
	try
		set sectionNames to paragraphs of cv("sections")
	on error msg
		display dialog "The CV data could not be read:" & return & return & msg buttons {"OK"} default button 1 with title appTitle with icon caution
		return false
	end try
	set sectionName to item 1 of sectionNames
	set lineNo to 1
	set formStep to 1
	repeat
		if formStep is 1 then
			set picked to choose from list sectionNames with title appTitle with prompt "Remove a line: which section is it in?" default items {sectionName} OK button name "Next" cancel button name "Back"
			if picked is false then return false
			if item 1 of picked is not sectionName then set lineNo to 1
			set sectionName to item 1 of picked
			set formStep to 2

		else if formStep is 2 then
			set entryLines to paragraphs of cv("entries " & quoted form of sectionName)
			set choices to {}
			repeat with i from 1 to count of entryLines
				set end of choices to (i as text) & ".  " & cut(item i of entryLines, 110)
			end repeat
			if lineNo > (count of choices) then set lineNo to 1
			set picked to choose from list choices with title appTitle with prompt "Which line should go? A line goes together with the indented lines under it." default items {item lineNo of choices} OK button name "Next" cancel button name "Back"
			if picked is false then
				set formStep to 1
			else
				repeat with i from 1 to count of choices
					if item i of choices is item 1 of picked then set lineNo to i
				end repeat
				set formStep to 3
			end if

		else
			set rows to false
			try
				set rows to paragraphs of cv("remove --preview --out " & quoted form of outFolder & " --section " & quoted form of sectionName & " --line " & lineNo)
			on error msg
				display dialog msg buttons {"Back"} default button 1 with title appTitle with icon caution
			end try
			if rows is false then
				set formStep to 2
			else
				set nearby to ""
				set previewFile to ""
				set pageNo to ""
				set lineCount to "1"
				repeat with p in rows
					set p to contents of p
					if p starts with "ctx: " then set nearby to nearby & return & cut(text 6 thru -1 of p, 100)
					if p starts with "wrote " then set previewFile to text 7 thru -1 of p
					if p starts with "page: " then set pageNo to ", page " & text 7 thru -1 of p
					if p starts with "lines: " then set lineCount to text 8 thru -1 of p
				end repeat
				repeat
					set choice to button returned of (display dialog "Preview — remove from " & sectionName & pageNo & " (✕):" & return & nearby & return & return & "Nothing changes until you click Approve." buttons {"Back", "See the PDF", "Approve"} default button 3 with title appTitle)
					if choice is "See the PDF" then
						do shell script "cd " & quoted form of toolRoot & " && open " & quoted form of previewFile
					else
						exit repeat
					end if
				end repeat
				if choice is "Back" then
					set formStep to 2
				else
					try
						set outText to cv("remove --approve --out " & quoted form of outFolder & " --section " & quoted form of sectionName & " --line " & lineNo & " --count " & lineCount)
					on error msg
						display dialog "Nothing was changed:" & return & return & msg buttons {"Back"} default button 1 with title appTitle with icon caution
						set formStep to 2
						set outText to ""
					end try
					set newFile to ""
					repeat with p in paragraphs of outText
						set p to contents of p
						if p starts with "approved " then set newFile to text 10 thru -1 of p
					end repeat
					if newFile is not "" then
						set fileName to do shell script "basename " & quoted form of newFile
						set choice to button returned of (display dialog "Approved. Removed from " & sectionName & "." & return & return & "Saved in " & dataFile & return & "The PDF is  " & fileName & "  in " & outFolder & "/typst" & return & "The earlier cv.yml is kept in " & cvFolder & "/.earlier" buttons {"Open the PDF", "Done"} default button 2 with title appTitle)
						if choice is "Open the PDF" then do shell script "cd " & quoted form of toolRoot & " && open " & quoted form of newFile
						return true
					end if
				end if
			end if
		end if
	end repeat
end removeLine
