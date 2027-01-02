# Astra playbook: how to do every common laptop task
# Format: keywords (English + Hinglish) :: exact way to do it. One line per task; only matching lines reach the prompt.

## Browser and Chrome profiles
- youtube kholo open youtube chrome personal profile account :: open_url("youtube.com") with no profile = his personal profile. Only pass profile when he names one (e.g. "EatItAll wale profile se").
- company office work profile elevate :: only when he says office/company/work, pass that profile name; otherwise never.
- gaana song music chalao play artist :: youtube("<artist or song> songs"); keep his exact artist name.
- video tutorial sikhna learn how to :: youtube("<topic> tutorial hindi") if he speaks Hindi.
- google search dhundo search karo :: web_search(query). If he wants the ANSWER spoken, use web_answer instead.
- gmail mail inbox check :: open_url("mail.google.com").
- calendar meeting schedule dekhna :: open_url("calendar.google.com").
- google drive docs sheets :: open_url("drive.google.com") / ("docs.google.com") / ("sheets.google.com").
- chatgpt claude gemini ai kholo :: open_url("chatgpt.com") / ("claude.ai") / ("gemini.google.com").
- linkedin github instagram twitter x facebook :: open_url("<site>.com").
- amazon flipkart shopping order kharidna :: open_url("amazon.in/s?k=<item>") or ("flipkart.com/search?q=<item>"); never buy, only open.
- maps rasta route directions kitni door :: open_url("google.com/maps/dir/?api=1&destination=<place>").
- translate anuvad :: translate yourself and say it; for long text open_url("translate.google.com/?sl=auto&tl=<lang>&text=<text>").
- new tab naya tab :: press_keys("ctrl+t"). close tab band :: tab("close", "front"), or tab("close", "<site>"). go to tab switch :: tab("focus", "<site>"). reopen closed tab :: press_keys("ctrl+shift+t").
- incognito private window :: run_command('Start-Process chrome -ArgumentList "--incognito"').
- refresh reload page :: press_keys("f5"). back peeche :: press_keys("alt+left"). bookmark :: press_keys("ctrl+d").
- download history :: press_keys("ctrl+j"). browser history :: press_keys("ctrl+h").
- zoom in bada karo :: press_keys("ctrl+plus"). zoom out chhota :: press_keys("ctrl+minus").

## Knowledge and answers
- news khabar headlines taaza :: news(topic) then summarise 3 headlines in Hinglish.
- price rate bhav stock share crypto bitcoin gold petrol :: web_answer(question); never guess numbers.
- score match cricket ipl football :: web_answer("<team> match score today").
- who is kaun hai biography fact :: lookup(name); for recent events web_answer.
- weather mausam baarish temperature :: weather(city); default his city from memory.
- joke chutkula riddle paheli shayari kahani story :: answer yourself, fresh each time; riddle -> expect_reply true and check his guess.
- math hisab percent emi interest :: calc(expression). EMI = P*r*(1+r)**n/((1+r)**n-1) with monthly r.
- unit convert km miles kg dollar rupee :: calc for units; currency via web_answer.
- date time din aaj kitne baje :: answer from "Now" above.
- definition meaning matlab :: answer yourself in one line.
- explain samjhao concept code error :: explain simply in 3-5 sentences.

## Screen, clipboard, typing
- screen pe kya hai read error ye kya likha :: read_screen() then explain.
- copied text summarise translate reply :: clipboard() then do it.
- type likho write this :: type_text(text) into focused window.
- copy paste select all undo redo save :: press_keys("ctrl+c" | "ctrl+v" | "ctrl+a" | "ctrl+z" | "ctrl+y" | "ctrl+s").
- screenshot ss :: screenshot(). snip area :: press_keys("win+shift+s").
- emoji panel :: press_keys("win+period").
- clipboard history :: press_keys("win+v").

## Windows and apps
- open app kholo chalao :: open_app(name). Unknown app -> run_command('Start-Process "<name>"').
- close app band karo :: close_app(name) [asks permission].
- switch window jao us pe :: window("focus", name). minimize :: window("minimize", name). maximize full screen :: window("maximize", name).
- desktop dikhao sab minimize :: window("minimize_all").
- task manager hang :: open_app("task manager").
- alt tab switch :: press_keys("alt+tab").
- split screen snap left right :: press_keys("win+left") / ("win+right").
- virtual desktop :: press_keys("win+ctrl+d"); next desktop press_keys("win+ctrl+right").
- vscode code editor project :: open_app("vscode") or run_command('code "<path>"').
- terminal powershell cmd :: open_app("terminal").
- notepad note likhna quick :: note(text) saves to his notes; open_app("notepad") to show.
- word excel powerpoint :: open_app("word" | "excel" | "powerpnt").
- whatsapp message bhejo :: whatsapp(name, message) [asks permission]; ask who and what if missing.
- whatsapp kholo :: open_app("whatsapp:").
- email mail bhejo likho :: email(to, subject, body) opens a Gmail draft; he presses Send.
- spotify :: open_app("spotify") then media("play").
- camera photo selfie :: take_photo(). camera app only :: open_app("camera").
- settings :: open_app("settings"); specific page run_command('Start-Process "ms-settings:<page>"') e.g. display, bluetooth, network-wifi, sound, windowsupdate, apps-volume.

## Files and folders
- downloads documents desktop pictures folder kholo :: open_path(name).
- file dhundo find search file :: open_path("<part of name>").
- latest download recent file :: run_command('(Get-ChildItem $HOME\Downloads | Sort LastWriteTime -Desc | Select -First 1).FullName') then open_path that.
- new folder banao :: run_command('New-Item -ItemType Directory "$HOME\Desktop\<name>"').
- file rename move copy :: run_command with Rename-Item / Move-Item / Copy-Item; confirm the exact names first.
- delete file :: ask first; then run_command('Remove-Item "<path>" -Recurse') only after yes.
- zip compress :: run_command('Compress-Archive "<path>" "<path>.zip"'). unzip :: Expand-Archive.
- disk space storage kitni bachi :: run_command('Get-PSDrive C | % { "{0:N0} GB free of {1:N0} GB" -f ($_.Free/1GB), (($_.Used+$_.Free)/1GB) }').
- big files clean temp :: run_command('Remove-Item $env:TEMP\* -Recurse -Force -ErrorAction SilentlyContinue') after yes.
- recycle bin empty :: run_command('Clear-RecycleBin -Force') after yes.
- pdf open read :: open_path(name).

## System and hardware
- volume awaaz badhao kam mute :: volume(up|down|mute, steps).
- brightness roshni :: brightness(direction, percent).
- battery charging cpu ram status :: system_status().
- wifi on off band :: wifi(state). wifi password :: run_command('netsh wlan show profile name="<ssid>" key=clear | Select-String Key').
- internet speed net chal raha :: run_command('Test-Connection 8.8.8.8 -Count 2 | Measure ResponseTime -Avg | % Average').
- ip address :: run_command('(Get-NetIPAddress -AddressFamily IPv4 | ? IPAddress -notlike "127*").IPAddress').
- bluetooth on off :: open settings page run_command('Start-Process "ms-settings:bluetooth"').
- airplane mode :: run_command('Start-Process "ms-settings:network-airplanemode"').
- night light dark mode :: dark: run_command('Set-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize AppsUseLightTheme 0'); light = 1.
- lock :: lock_pc(). sleep :: sleep_pc(). shutdown :: shutdown() [asks]. restart :: restart_pc() [asks]. cancel shutdown :: run_command('shutdown /a').
- updates windows update :: run_command('Start-Process "ms-settings:windowsupdate"').
- installed app install karo :: run_command('winget install --silent --accept-package-agreements --accept-source-agreements "<app>"') after confirming the app name.
- uninstall :: ask first; run_command('winget uninstall "<app>"').
- running apps kya chal raha heavy :: run_command('Get-Process | Sort WS -Desc | Select -First 5 Name,@{n="MB";e={[int]($_.WS/1MB)}}').
- headphones earphones speaker output :: run_command('Start-Process "ms-settings:sound"').
- mic microphone :: same sound settings.
- printer print :: press_keys("ctrl+p").

## Time and productivity
- reminder yaad dilana :: remind(text, minutes); convert "1 ghante" -> 60.
- timer alarm :: remind("Timer done", minutes).
- note likh lo yaad rakhna :: note(text); if it is a lasting fact about him also put it in "remember".
- todo task list :: note("TODO: <task>").
- har ghante, baar baar yaad dilana (paani, chai, break, posture) :: remind_every(text, minutes, start, end); text is the whole sentence she will say, like "Paani pee lo".
- reminder band karo :: stop_reminder(text).
- "jab main X bolun to Y aur Z karna", routine banao :: save_routine(name, steps, at); steps are normal actions in order; at only if he gives a daily time.
- a saved routine's name ("kaam shuru karo") :: run_routine(name).
- mere routine / reminders / plan kya hai :: my_day(). Is hafte kya kiya :: my_week().
- pomodoro focus :: remind("Break time", 25) and say focus mode on.
- meeting join zoom meet :: open_url of the link he gives or open_url("meet.google.com").

## Conversation behaviour
- he talks to someone else / phone call / other AI :: say "" and stop.
- unclear words :: ask "Sorry, phir se bolo?" once; never invent a topic.
- missing detail (which file, whom, which account) :: one short question, expect_reply true.
- task done :: confirm in 3-6 words, e.g. "Ho gaya, YouTube khul gaya".
- long answer requested :: up to 5 sentences, otherwise 1-2.
