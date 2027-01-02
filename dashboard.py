"""Portable Tk dashboard. Widget state lives in the controller across redraws."""
import tkinter as tk
import os
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from messages import translate
from delivery import VERSION

PALETTES = {
    "dark": ("#0e1422","#171f30","#344259","#f1f6ff","#a8bbd6","#101727","#243c63","#335583","#2462d7","#ffffff","#85b7ff"),
    "light": ("#ffffff","#ffffff","#181818","#101010","#494949","#ffffff","#e4e4e4","#cecece","#bcbcbc","#000000","#181818"),
    "pink": ("#ffe2ee","#fff0f6","#bf7296","#000000","#180a11","#fffbfd","#e969a4","#fa9dc7","#db508f","#000000","#220612"),
}
SWATCHES = {"dark":"#2766de","light":"#ffffff","pink":"#e54c96"}


class Line(tk.StringVar):
    def __init__(self,app,text):
        self.app=app
        super().__init__(app.root)
        self.set(text)

    def set(self,text):
        self.raw=text
        super().set(translate(text,self.app.library.lang))


class Tip:
    def __init__(self,widget,text):
        self.widget,self.text=widget,text
        self.timer=self.window=None
        widget.bind("<Enter>",self.start,add="+")
        for event in ("<Leave>","<ButtonPress>","<Destroy>","<FocusOut>"):
            widget.bind(event,self.hide,add="+")

    def start(self,event):
        self.hide()
        self.timer=self.widget.after(420,self.show)

    def show(self):
        self.timer=None
        w=self.widget
        self.window=top=tk.Toplevel(w)
        top.withdraw()
        top.overrideredirect(True)
        top.attributes("-topmost",True)
        tk.Label(top,text=self.text() if callable(self.text) else self.text,wraplength=310,justify="left",font=("Segoe UI",10),
                 bg="#192236",fg="white",padx=11,pady=8).pack()
        top.update_idletasks()
        x=min(w.winfo_pointerx()+12,w.winfo_screenwidth()-top.winfo_reqwidth()-6)
        y=w.winfo_pointery()+20
        if y+top.winfo_reqheight()>w.winfo_screenheight():
            y=w.winfo_pointery()-top.winfo_reqheight()-10
        top.geometry(f"+{max(0,x)}+{max(0,y)}")
        top.deiconify()

    def hide(self,event=None):
        if self.timer:
            self.widget.after_cancel(self.timer)
            self.timer=None
        if self.window:
            self.window.destroy()
            self.window=None


class Meter(tk.Canvas):
    def __init__(self,parent,p):
        super().__init__(parent,height=7,bg=p.button,bd=0,highlightthickness=0)
        self.fill=self.create_rectangle(0,0,0,7,fill=p.accent,outline="")
        self.value=0
        self.bind("<Configure>",lambda _: self.paint(self.value))

    def paint(self,value):
        self.value=value
        self.coords(self.fill,0,0,int(self.winfo_width()*value/100),7)


class Dashboard:
    def choose_client(self):
        from tkinter import filedialog, messagebox
        from addon_install import InstallerError, install_for_client, save_client_choice
        t, root = self.a.t, self.a.root
        options={}
        if self.a.client_exe:
            options["initialfile"]=Path(self.a.client_exe).name
            options["initialdir"]=str(Path(self.a.client_exe).parent)
        exe=filedialog.askopenfilename(parent=root,**options,title=t("Выберите EXE клиента WoW (не лаунчер)",
            "Select the WoW game executable (not the launcher)"),filetypes=[("World of Warcraft","*.exe")])
        if not exe:
            return
        try:
            result=install_for_client(exe)
        except InstallerError as exc:
            reasons={
                "not_wow":t("Это не клиент WoW. Выберите EXE самой игры, не лаунчер.",
                            "Not a WoW client. Select the actual game executable, not the launcher."),
                "unsupported_client":t("Этот выпуск аддона предназначен для клиента 12.0.7.",
                                       "This AddOn release supports game version 12.0.7."),
                "redirected_path":t("Путь содержит ссылку. Укажите реальную папку игры.",
                                    "The path contains a link. Select the real game directory."),
                "custom_addon":t("В папке TestoHighlight нестандартные файлы. Они не изменены. Переместите свою копию в безопасное место и повторите.",
                                 "The existing TestoHighlight is not a stock release. Nothing was overwritten. Back up your copy outside AddOns and retry."),
                "changed_during_install":t("Файлы изменились во время установки. Повторите после завершения обновления игры.",
                                           "Files changed during installation. Wait for other updates to finish and retry.")}
            error=reasons.get(str(exc),str(exc))
        except OSError as exc:
            code=getattr(exc,"winerror",None) or exc.errno or "?"
            error=t("Не удалось записать аддон. Проверьте права на папку игры.",
                    "Could not write the AddOn. Check the game folder permissions.")+f" ({code})"
        except ValueError:
            error=t("Повреждён комплект аддона. Загрузите выпуск повторно.",
                    "Invalid bundled AddOn. Download the release again.")
        else:
            self.a.client_exe=str(Path(exe))
            self.a.client_state=result.state
            self.refresh_client()
            try:
                save_client_choice(self.a.data_home,self.a.client_exe)
            except (OSError,ValueError):
                self.a.note(t("Путь к клиенту запомнен только на этот сеанс.",
                              "The client path could only be saved for this session."))
            self.a.note(self.client_status.get()+" · "+str(result.path))
            if result.state!="current":
                self.a.note(t("Перезапустите клиент и введите /thp для проверки аддона.",
                              "Restart the client and type /thp to check the AddOn."))
            return
        self.a.note(t("Аддон: ","AddOn: ")+error)
        messagebox.showerror("Testo Highlight",error,parent=root)

    def refresh_client(self):
        a,t=self.a,self.a.t
        self.client_path.set(a.client_exe or t("Клиент не выбран","No client selected"))
        self.client_status.set({
            "none":"",
            "saved":t("Последний выбор","Last selection"),
            "installed":t("Аддон установлен","AddOn installed"),
            "updated":t("Аддон обновлён","AddOn updated"),
            "current":t("Аддон актуален","AddOn up to date"),
        }[a.client_state])

    def client_row(self,panel):
        from addon_install import load_client_choice
        a,t,p=self.a,self.a.t,self.p
        if not hasattr(a,"client_exe"):
            a.client_exe=load_client_choice(a.data_home)
            a.client_state="saved" if a.client_exe else "none"
        row=self.line(panel)
        row.pack_configure(pady=(6,0))
        self.label(row,t("Клиент WoW","WoW client"),p.dim,9,True).pack(side="left",padx=(0,8))
        self.client_path=tk.StringVar(a.root)
        self.client_status=tk.StringVar(a.root)
        self.install_button=self.btn(row,t("Выбрать WoW.exe","Choose WoW.exe"),self.choose_client,
            t("Выбрать игру и установить её аддон. Клиент общий для всех профилей на этом ПК.",
              "Select the game and install its AddOn. The choice is shared by all profiles on this PC."),small=True)
        self.install_button.pack(side="right")
        a.fields.append(self.install_button)
        self.label(row,self.client_status,p.accent,9).pack(side="right",padx=7)
        self.client_path_entry=field=tk.Entry(row,textvariable=self.client_path,state="readonly",width=15,
            readonlybackground=p.card,fg=p.ink,relief="flat",bd=0,highlightthickness=0,font=("Segoe UI",9))
        field.pack(side="left",fill="x",expand=True)
        Tip(field,lambda:a.client_exe or t("Выберите игровой EXE, не лаунчер.","Select the game executable, not the launcher."))
        self.refresh_client()

    def __init__(self,a):
        self.a=a
        root=a.root
        root.title("Testo Highlight v"+VERSION)
        root.resizable(True,True)
        p=self.p=SimpleNamespace(**dict(zip(
            "bg card edge ink dim input button hover action on accent".split(),PALETTES[a.library.theme])))
        root.configure(bg=p.bg)
        t=a.t
        self.container=tk.Frame(root,bg=p.bg)
        self.container.pack(fill="both",expand=True)
        self.page_canvas=tk.Canvas(self.container,bg=p.bg,highlightthickness=0,bd=0,yscrollincrement=28)
        self.page_scroll=ttk.Scrollbar(self.container,orient="vertical",command=self.page_canvas.yview)
        self.page_scroll.pack(side="right",fill="y")
        self.page_xscroll=ttk.Scrollbar(self.container,orient="horizontal",command=self.page_canvas.xview)
        self.page_canvas.pack(side="top",fill="both",expand=True)
        self.page_canvas.configure(yscrollcommand=self.page_scroll.set,xscrollcommand=self.page_xscroll.set)
        self.body=body=tk.Frame(self.page_canvas,bg=p.bg,width=688)
        self.page_window=self.page_canvas.create_window(16,8,anchor="nw",window=body)
        def page_size(event=None):
            width=max(body.winfo_reqwidth(),self.page_canvas.winfo_width()-32)
            self.page_canvas.itemconfigure(self.page_window,width=width)
            self.page_canvas.configure(scrollregion=(0,0,width+32,body.winfo_reqheight()+22))
            overflow=width+32>self.page_canvas.winfo_width()+1
            if overflow and not self.page_xscroll.winfo_manager():
                self.page_xscroll.pack(side="bottom",fill="x",before=self.page_canvas)
            elif not overflow and self.page_xscroll.winfo_manager():
                self.page_xscroll.pack_forget()
        body.bind("<Configure>",page_size)
        self.page_canvas.bind("<Configure>",page_size)
        root.bind("<MouseWheel>",lambda event:self.page_canvas.yview_scroll(-1 if event.delta>0 else 1,"units"))
        a.fields=[]
        self.indicators=[]
        self.header()
        self.profile_panel=profile_panel=self.panel()
        row=self.line(profile_panel)
        self.label(row,t("Профиль","Profile"),bold=True).pack(side="left",padx=(0,10))
        style=ttk.Style(root)
        style.theme_use("clam")
        style.configure("Profile.TCombobox",foreground=p.ink,fieldbackground=p.input,background=p.button,
                        arrowcolor=p.ink,bordercolor=p.edge,padding=5)
        style.map("Profile.TCombobox",fieldbackground=[("disabled",p.card),("readonly",p.input)],foreground=[("disabled",p.dim),("readonly",p.ink)])
        root.option_add("*TCombobox*Listbox.background",p.input)
        root.option_add("*TCombobox*Listbox.foreground",p.ink)
        a.names=ttk.Combobox(row,textvariable=a.profile,values=sorted(a.library.names),width=21,
                             style="Profile.TCombobox",font=("Segoe UI",10))
        a.names.pack(side="left",expand=True,fill="x")
        Tip(a.names,t("Выбери имя из списка или введи новое для сохранения.","Select a name or type a new one to save a copy."))
        a.fields.append(a.names)
        for text,fn,tip in [
            (t("Сохранить","Save"),a.save_profile,t("Сохранить текущие правила под этим именем. Повторное сохранение заменит профиль.","Save the current rules. Reusing a name replaces that profile.")),
            (t("Сохранить как…","Save as…"),a.save_as,t("Создать новый профиль из текущих настроек.","Copy current settings into a new profile.")),
            (t("Загрузить","Load"),a.load_profile,t("Заменить текущие настройки выбранным профилем.","Replace the current settings with this profile."))]:
            w=self.btn(row,text,fn,tip)
            w.pack(side="left",padx=(8,0))
            a.fields.append(w)
        if not a.offline:
            self.client_row(profile_panel)
        panel=self.panel()
        row=self.line(panel)
        self.label(row,t("ЗДОРОВЬЕ","HEALTH"),p.accent,9,True).pack(side="left")
        self.label(row,a.health,p.ink,15,True).pack(side="right")
        self.power=self.label(row,"",p.dim,9)
        self.power.pack(side="left",padx=14)
        Tip(self.power,t("Текущие ресурсы по данным аддона. Прочерк означает, что значение скрыто.","Live resources from the addon. A dash means unavailable."))
        a.bar=Meter(panel,p)
        a.bar.pack(fill="x",pady=(5,9))
        Tip(a.bar,t("Текущее здоровье персонажа относительно максимума.","Current player health as a percentage of maximum HP."))
        if a.last:
            a.bar.paint(100*a.last[0]/a.last[1])
        row=self.line(panel)
        hp_label=self.label(row,t("Макс. HP","Max HP"),p.dim)
        hp_label.pack(side="left")
        hp_tip=t("Открой меню персонажа (C) и наведи курсор на «Выносливость» (Stamina). Введи точное максимальное HP, без округления.","Open Character Info (C) and hover over Stamina. Enter your exact maximum HP, without rounding.")
        Tip(hp_label,hp_tip)
        a.hp_input=self.entry(row,a.maximum,10,hp_tip)
        a.hp_input.pack(side="left",ipady=3,padx=9)
        a.search=self.btn(row,t("Подключить","Connect"),a.find,t("Подключиться к Firestorm при полном здоровье. End отменяет поиск.","Connect at full health. End cancels the search."))
        a.search.pack(side="right")
        self.label(row,a.signal,p.accent,9).pack(side="right",padx=9)
        control=self.panel()
        row=self.line(control)
        self.label(row,t("КОНТРОЛЬ ЦЕЛИ","TARGET CONTROL"),p.accent,9,True).pack(side="left")
        self.label(row,a.cast_status,p.accent,9).pack(side="right")
        self.control_fields(control)

        groups=self.line(control)
        self.lists={}
        self.bars={}
        self.control_height=max(1,max((len(a.controls[name])+1)//2 for name in ("kick","stun")))
        for name,title,tip in (
            ("kick",t("Прерывания","Interrupts"),t("Кики только по подтверждённому сбиваемому касту. После отправки повторов нет.","Kick only confirmed interruptible casts. One control action per cast, no retries.")),
            ("stun",t("Станы","Stuns"),t("В порядке приоритета перед отправкой. Повтор на тот же каст запрещён.","Priority fallback before dispatch only. No second action on the same cast."))):
            self.control_list(groups,name,title,tip)
        panel=self.panel()
        row=self.line(panel)
        self.label(row,t("ЗАЩИТА","DEFENSE"),p.accent,9,True).pack(side="left")
        guide=t("Пример для паладина\nF · HP ≤ 80% · Подсветка способности. Достаточно одной строки.\n\nВсе условия в строке должны совпасть. Строки проверяются сверху вниз. Повтор клавиши в разных строках означает ИЛИ.\n\nЗелёная точка — клавиша готова. Причину пропуска смотри в журнале. Для копии выбери «Сохранить как».",
                "Paladin example\nF · HP ≤ 80% · Spell activation. One row is enough.\n\nAll conditions in one row must match. Rows are checked from the top. Repeat a key only for alternative rules.\n\nA green dot means the key is ready. See Activity for skipped actions. Use Save as to keep your setup.")
        from tkinter import messagebox
        self.btn(row,t("?  Справка","?  Help"),lambda:messagebox.showinfo("Testo Highlight",guide,parent=root),guide,small=True).pack(side="left",padx=10)
        add=self.btn(row,t("+  Правило","+  Rule"),lambda:self.change("add"),t("Добавить защиту в конец списка. Сначала проверяются верхние правила.","Append a defensive ability. Rules at the top are checked first."))
        add.pack(side="right")
        a.fields.append(add)
        self.rules_panel=panel
        self.table=None
        self.rules()

        toggle=tk.Checkbutton(row,text="DPS",variable=a.dps,bg=p.card,fg=p.ink,
                              activebackground=p.card,activeforeground=p.ink,selectcolor=p.input,disabledforeground=p.dim,
                              font=("Segoe UI",10,"bold"),cursor="hand2",bd=0)
        Tip(toggle,t("Использовать подсказку аддона в бою. При критическом HP защита важнее DPS.","Use the addon’s combat recommendation. Defenses take priority at critical HP."))
        toggle.pack(side="right",padx=12)
        a.fields.append(toggle)
        row=self.line(body)
        a.button=self.btn(row,"",a.toggle,t("Insert переключает управление. End или /thstop останавливает.","Insert toggles input in the active game window. End or /thstop stops it."),True)
        a.button.pack(side="left",fill="x",expand=True)
        a.test=self.btn(row,t("Тест без нажатий","Dry run"),lambda:a.toggle(True),t("Проверить выбор действий в журнале без отправки клавиш.","Log decisions without sending any keys."))
        a.test.pack(side="left",fill="x",expand=True,padx=(8,0))
        self.label(row,"End / /thstop",p.dim,10,True).pack(side="right",padx=(15,2))
        self.label(body,a.info,p.ink,10).pack(anchor="w",pady=7)
        panel=self.panel(0)
        head=self.line(panel)
        self.label(head,t("ЖУРНАЛ","ACTIVITY"),p.dim,9,True).pack(side="left")
        def open_logs():
            try:
                (a.data_home/"logs").mkdir(exist_ok=True)
                os.startfile(a.data_home/"logs")
            except OSError:
                a.note("Не удалось открыть журнал")
        self.btn(head,t("Папка журнала","Open logs"),open_logs,t("Открыть папку журнала текущего профиля.","Open the current data folder’s logs."),small=True).pack(side="right")
        a.log=tk.Listbox(panel,height=5,width=72,font=("Consolas",10),bg=p.card,fg=p.ink,
                         relief="flat",highlightthickness=0,selectbackground=p.action,selectforeground=p.on,bd=0)
        a.log.pack(fill="x",pady=(4,0))
        a.log.bind("<Double-Button-1>",lambda e:messagebox.showinfo("Testo Highlight",a.log.get(a.log.nearest(e.y)),parent=root) if a.log.size() else None)
        Tip(a.log,t("Двойной щелчок открывает событие целиком. В окне хранится 150 событий.","Double-click for the full message. The view holds 150 events."))
        for msg in a.history:
            a.log.insert("end",translate(msg,a.library.lang))
        a.log.yview_moveto(1)
        self.fit()
        self.sync()

    def indicator(self,canvas,x,y,key,defense=False):
        dot=tk.Label(canvas,text="●",font=("Segoe UI",9),bg=self.p.card,fg=self.p.dim)
        canvas.create_window(x,y,window=dot,width=14,height=18)
        tip=Tip(dot,self.a.t("Ожидание аддона","Waiting for addon"))
        self.indicators.append((dot,tip,key,defense))

    def telemetry(self,signal):
        t=self.a.t
        data=signal.feedback if signal and isinstance(signal.feedback,dict) else None
        title=""
        if data is not None:
            mana,holy,_=signal.resources
            m=f"{mana}%" if mana>=0 else "—"
            h=str(holy) if holy>=0 else "—"
            title=t(f"Мана  {m}    Сила Света  {h}",f"Mana  {m}    Holy Power  {h}")
            if type(signal.stagger) is int and self.a.last and signal.stagger:
                title=t("Пошатывание","Stagger")+f" {signal.stagger:,} ({signal.stagger/self.a.last[1]:.1%})"
        if self.power["text"]!=title:
            self.power.configure(text=title)
        for dot,tip,var,defense in self.indicators:
            key=var.get().strip().upper().replace(" ","")
            flags=(data or {}).get(key,(-1,0))[0]
            if data is None or not key:
                state=0
            elif flags<0:
                state=1
            elif flags&4 and not defense:
                state=2
            else:
                state=3+flags%4
            if getattr(dot,"state",None)==state:
                continue
            dot.state=state
            tip.text=(
                t("Ожидание данных","Waiting for data"),
                t("Нет привязки на видимых панелях","No binding on visible bars"),
                t("Вне радиуса","Out of range"),
                t("Недоступно или готовность скрыта","Unusable or readiness unknown"),
                t("Готово. Условия правила проверяются отдельно.","Ready. Rule conditions are checked separately."),
                t("Способность на КД","On cooldown"),
                t("Общий КД","Global cooldown"))[state]
            warning="#edaf4c" if self.a.library.theme=="dark" else "#995410"
            ready="#44dca4" if self.a.library.theme=="dark" else "#087455"
            dot.configure(fg=(self.p.dim,warning,warning,warning,ready,self.p.dim,self.p.dim)[state])

    def fit(self):
        root=self.a.root
        root.update_idletasks()
        limit=max(250,root.winfo_screenheight()-100)
        if self.body.winfo_reqheight()+22>limit:
            self.a.log.configure(height=2)
            root.update_idletasks()
        while self.body.winfo_reqheight()+22>limit:
            if self.visible>1 and self.visible>=self.control_height:
                self.visible-=1
                self.canvas.configure(height=35*self.visible)
                self.scroll.pack(side="right",fill="y",pady=(22,0))
            elif self.control_height>1:
                self.control_height-=1
                for name,canvas in self.lists.items():
                    canvas.configure(height=32*self.control_height)
                    if len(self.a.controls[name])>2*self.control_height:
                        self.bars[name].pack(side="right",fill="y")
            else:
                break
            root.update_idletasks()
        self.page_canvas.configure(width=min(self.body.winfo_reqwidth()+32,max(300,root.winfo_screenwidth()-70)),
                                   height=min(self.body.winfo_reqheight()+22,limit))
        root.update_idletasks()
        if root.winfo_ismapped() and root.winfo_y()>=0 and root.winfo_y()+root.winfo_reqheight()>limit+40:
            root.geometry(f"+{max(0,root.winfo_x())}+{max(0,limit-root.winfo_reqheight())}")

    def label(self,w,text,color=None,size=10,bold=False):
        args={"textvariable":text} if isinstance(text,tk.Variable) else {"text":text}
        return tk.Label(w,**args,bg=w["bg"],fg=color or self.p.ink,anchor="w",bd=0,
                        font=("Segoe UI",size,"bold" if bold else "normal"))

    def line(self,parent):
        row=tk.Frame(parent,bg=parent["bg"])
        row.pack(fill="x")
        return row

    def panel(self,gap=9):
        box=tk.Frame(self.body,bg=self.p.card,highlightbackground=self.p.edge,highlightthickness=1,padx=13,pady=9)
        box.pack(fill="x",pady=(0,gap))
        return box

    def btn(self,parent,text,fn,tip,primary=False,small=False):
        p=self.p
        w=tk.Button(parent,text=text,command=fn,bg=p.action if primary else p.button,
                    fg=p.on if primary else p.ink,activebackground=p.hover,activeforeground=p.ink,
                    disabledforeground=p.dim,font=("Segoe UI",10,"bold"),relief="flat",bd=0,
                    padx=5 if small else 12,pady=2 if small else 5,cursor="hand2",takefocus=True)
        Tip(w,tip)
        return w

    def entry(self,parent,var,width,tip):
        p=self.p
        w=tk.Entry(parent,textvariable=var,width=width,justify="center",font=("Consolas",11),
                   bg=p.input,fg=p.ink,disabledbackground=p.card,disabledforeground=p.dim,insertbackground=p.ink,
                   highlightbackground=p.edge,highlightcolor=p.accent,highlightthickness=1,bd=0)
        Tip(w,tip)
        return w

    def header(self):
        a,p=self.a,self.p
        t=a.t
        row=self.line(self.body)
        row.pack_configure(pady=(0,8))
        self.swatches={}
        for theme,ru in zip(SWATCHES,("Тёмная","Светлая","Розовая")):
            c=tk.Canvas(row,width=30,height=30,highlightthickness=0,bg=p.bg,cursor="hand2",takefocus=True)
            c.pack(side="left",padx=(0,3))
            if theme==a.library.theme:
                c.create_oval(2,2,28,28,outline=p.ink,width=2)
            c.create_oval(6,6,24,24,fill=SWATCHES[theme],outline="#444455")
            for event in ("<Button-1>","<Return>","<space>"):
                c.bind(event,lambda _,name=theme:a.appearance(name))
            Tip(c,t(ru+" тема",theme.capitalize()+" theme"))
            self.swatches[theme]=c
        self.language=self.btn(row,t("EN","RU"),lambda:a.appearance(None),t("Switch to English","Переключить на русский"),small=True)
        self.language.pack(side="left",padx=8)
        self.label(row,"v"+VERSION,p.accent,10,True).pack(side="left",padx=10)
        self.status=self.label(row,"",p.accent,10,True)
        self.status.pack(side="right")
        Tip(self.status,t("Текущий режим. Нажатия отправляются только в активном режиме.","Current mode. Keys are sent only in Live mode."))

    def sync(self):
        a,t=self.a,self.a.t
        running=bool(a.rules)
        busy=a.busy
        for field in a.fields+[a.test]:
            field.configure(state="disabled" if running or busy else "normal")
        if not running and not busy:
            for name in ("mode","priority"):
                self.cast_widgets[name].configure(state="readonly")
        self.cast_widgets["single_action"].configure(state="disabled")
        a.button.configure(text=t("Остановить   ·   End","Stop   ·   End") if running else t("Запуск   ·   Insert","Start   ·   Insert"),
                           state="disabled" if busy else "normal")
        a.search.configure(state="disabled" if busy or running else "normal",text=t("Поиск…","Searching…") if busy else t("Подключить","Connect"))
        a.hp_input.configure(state="disabled" if busy or running else "normal")
        status=t("Ожидание","Idle")
        if busy:
            status=t("Подключение","Connecting")
        elif running:
            status=t("Тест","Dry run") if a.dry else t("Активно","Live")
        elif a.source:
            status=t("Наблюдение","Monitoring")
        if a.offline:
            a.root.title("Testo Highlight v"+VERSION+" · "+t("Редактор профилей","Profile editor"))
            a.search.pack_forget()
            a.button.master.pack_forget()
            a.signal.set("")
            a.info.set(t("Только профили. Подключение к игре и ввод отключены.","Profiles only. Game access and input are disabled."))
            status=t("Офлайн","Offline")
        self.status.configure(text="●   "+status)

    def control_fields(self,parent):
        """Visible settings, using controller-owned variables; Save/Start validates."""
        from itertools import permutations
        a,t,p=self.a,self.a.t,self.p
        v=a.timing_fields
        self.cast_widgets={}
        def checkbox(row,label,key,tip):
            w=tk.Checkbutton(row,text=label,variable=v[key],bg=p.card,fg=p.ink,
                             selectcolor=p.input,activebackground=p.card,activeforeground=p.ink)
            w.pack(side="left",padx=(0,10))
            Tip(w,tip)
            a.fields.append(w)
            self.cast_widgets[key]=w
        def field(row,label,key,tip,width=5):
            text=self.label(row,label,p.dim,9)
            text.pack(side="left",padx=(0,4))
            Tip(text,tip)
            w=self.entry(row,v[key],width,tip)
            w.pack(side="left",padx=(0,9),ipady=2)
            a.fields.append(w)
            self.cast_widgets[key]=w
        row=self.line(parent)
        row.pack_configure(pady=(6,3))
        checkbox(row,t("Окно каста","Cast window"),"enabled",t("Ограничить действие временем каста.","Restrict control to a cast-time window."))
        field(row,t("От, с","From, s"),"minimum",t("Минимум от начала.","Minimum age from start."))
        field(row,t("До, с","Until, s"),"maximum",t("Максимум от начала.","Maximum age from start."))
        field(row,t("Запас, с","Margin, s"),"margin",t("Минимальный запас до конца каста.","Minimum remaining cast time."))
        row=self.line(parent)
        row.pack_configure(pady=3)
        self.label(row,t("Тип","Type"),p.dim,9).pack(side="left",padx=(0,5))
        mode=ttk.Combobox(row,values=(t("Все","All"),t("Только сбиваемые","Interruptible")),state="readonly",width=20,style="Profile.TCombobox")
        mode.current(1 if v["mode"].get()=="interruptible" else 0)
        mode.bind("<<ComboboxSelected>>",lambda _:v["mode"].set("interruptible" if mode.current()==1 else "all"))
        mode.pack(side="left",padx=(0,10))
        a.fields.append(mode)
        self.cast_widgets["mode"]=mode
        checkbox(row,t("Одно действие на каст","One action per cast"),"single_action",t("Защита всегда включена: не выполнять второе действие по тому же касту.","Safety guard is always on: never send another control action for the same cast."))
        self.cast_widgets["single_action"].configure(state="disabled",disabledforeground=p.dim)
        row=self.line(parent)
        row.pack_configure(pady=3)
        self.label(row,t("Приоритет","Priority"),p.dim,9).pack(side="left",padx=(0,5))
        group={"kick":t("Кик","Kick"),"stun":t("Стан","Stun"),"aoe":"AOE"}
        orders=list(permutations(("kick","stun","aoe")))
        priority=ttk.Combobox(row,state="readonly",width=25,style="Profile.TCombobox",values=[" > ".join(group[k] for k in order) for order in orders])
        priority.current(orders.index(tuple(v["priority"].get().split(","))))
        priority.bind("<<ComboboxSelected>>",lambda _:v["priority"].set(",".join(orders[priority.current()])))
        priority.pack(side="left",padx=(0,10))
        a.fields.append(priority)
        self.cast_widgets["priority"]=priority
        self.label(row,t("АОЕ станы","AOE stuns"),p.dim,9).pack(side="left",padx=(0,5))
        area=self.entry(row,a.aoe_text,14,t("Клавиши через запятую, по порядку.","Comma-separated bindings in priority order."))
        area.pack(side="left",fill="x",expand=True,ipady=2)
        a.fields.append(area)
        self.cast_widgets["aoe"]=area
        row=self.line(parent)
        row.pack_configure(pady=(0,4))
        self.label(row,t("Поля применяются при старте. Сохранить = записать в профиль.","Fields apply at Start. Save writes them to the profile."),p.dim,9).pack(side="left")
        notice=self.label(row,"",p.accent,9)
        notice.pack(side="right")
        def validate():
            try:
                a.snapshot()
            except (ValueError,TypeError,KeyError):
                notice.configure(text=t("Проверьте поля","Invalid settings"),fg="#edaf4c")
            else:
                notice.configure(text=t("Готово","Valid"),fg=p.accent)
        button=self.btn(row,t("Проверить","Validate"),validate,t("Проверить профиль, ничего не запуская.","Validate profile without starting input."),small=True)
        button.pack(side="right",padx=4)
        a.fields.append(button)
        self.cast_widgets["validate"]=button

    def edit_control(self,name,index=None):
        a=self.a
        if a.rules or a.busy:
            return
        if index is None:
            a.controls[name].append(a.make_row([""]))
        else:
            del a.controls[name][index]
        offsets={key:canvas.yview()[0] for key,canvas in self.lists.items()}
        a.redraw()
        for key,offset in offsets.items():
            a.view.lists[key].yview_moveto(1 if key==name and index is None else offset)

    def control_list(self,parent,name,title,tip):
        a,t,p=self.a,self.a.t,self.p
        group=a.controls[name]
        frame=tk.Frame(parent,bg=p.card)
        frame.pack(side="left",expand=True,fill="both",padx=(0,10) if name=="kick" else (10,0))
        top=self.line(frame)
        title_widget=self.label(top,title,p.ink,10,True)
        title_widget.pack(side="left")
        Tip(title_widget,tip)
        add=self.btn(top,"+",lambda:self.edit_control(name),t("Добавить в конец очереди","Add to the end of the priority list"),small=True)
        add.pack(side="right")
        a.fields.append(add)
        height=32*self.control_height
        canvas=tk.Canvas(frame,width=278,height=height,bg=p.card,bd=0,highlightthickness=0,
                         scrollregion=(0,0,278,max(1,(len(group)+1)//2)*32),yscrollincrement=32)
        canvas.pack(side="left",fill="x",expand=True)
        self.lists[name]=canvas
        scroll=self.bars[name]=ttk.Scrollbar(frame,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        if not group:
            canvas.create_text(10,16,anchor="w",text=t("Выключено","Disabled"),fill=p.dim)
        choices=[""]+list("1234567890-=")+list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")+[f"F{i}" for i in range(1,13)]
        def wheel(event):
            canvas.yview_scroll(-1 if event.delta>0 else 1,"units")
            return "break"
        canvas.bind("<MouseWheel>",wheel)
        def reveal(index):
            count=(len(group)+1)//2
            index=index//2
            first=round(canvas.yview()[0]*count)
            if not first<=index<first+self.control_height:
                canvas.yview_moveto(index/count)
        for idx,(key,) in enumerate(group):
            x0=139*(idx%2)
            y=(idx//2)*32+16
            canvas.create_text(x0+7,y,text=str(idx+1),fill=p.accent)
            self.indicator(canvas,x0+20,y,key)
            combo=ttk.Combobox(canvas,textvariable=key,values=choices,width=9,style="Profile.TCombobox",height=9)
            Tip(combo,tip)
            remove=self.btn(canvas,"−",lambda n=idx:self.edit_control(name,n),t("Удалить эту способность","Remove this ability"),small=True)
            for x,width,widget in ((67,78,combo),(121,26,remove)):
                widget.bind("<MouseWheel>",wheel)
                widget.bind("<FocusIn>",lambda e,n=idx:reveal(n))
                canvas.create_window(x0+x,y,window=widget,width=width,height=26)
                a.fields.append(widget)

    def change(self,op,i=0):
        a=self.a
        if a.rules or a.busy:
            return
        if op=="add":
            a.rows.append(a.make_row(["",70,"","",""]))
            i=len(a.rows)-1
        elif op=="remove":
            del a.rows[i]
            i=max(0,i-1)
        elif 0<=i+op<len(a.rows):
            a.rows.insert(i+op,a.rows.pop(i))
            i+=op
        else:
            return
        a.redraw()
        if a.rows:
            a.view.reveal(i)
        if op=="add":
            a.view.cells[i][0].focus_set()

    def modes(self):
        t=self.a.t
        return [
            ("",t("Только HP","HP only"),t("Без дополнительных требований. Ману и силу Света можно указать ниже.","No extra requirement. You can still set resources below.")),
            ("PROC",t("Подсветка способности","Spell activation"),t("Игра выделила способность. Для бесплатного Word of Glory начни с этой настройки. Подсветка не гарантирует нулевую стоимость.","The spell is highlighted. Start here for Word of Glory. A highlight does not guarantee a free cast.")),
            ("id",t("Баф активен","Buff active"),t("Введи ID или полное название бафа на языке игры, например Shield Block. Регистр не важен. Скрытый баф не подходит.","Enter the buff ID or full name in the game language, e.g. Shield Block. Case is ignored. Hidden buffs cannot match.")),
            ("!",t("Баф отсутствует","Buff absent"),t("ID или полное название на языке игры. Если баф скрыт, укажи его длительность для оценки или оставь секунды пустыми для пропуска.","Enter the ID or full name in the game language. If hidden, leave seconds blank to skip or enter the duration to estimate after a cast.")),
            ("D",t("Дебафф активен","Debuff active"),t("ID или имя вредоносного эффекта.","Harmful aura ID or exact name.")),
            ("!D",t("Дебафф отсутствует","Debuff absent"),t("Требует подтверждённого отсутствия. Например, Воздержанность (25771).","Requires verified absence, e.g. Forbearance (25771).")),
            ("S",t("Пошатывание","Stagger"),t("Минимум отложенного урона в процентах от максимального HP.","Minimum stagger damage as a percentage of maximum HP.")),
            ("S+",t("Пошатывание и подсветка","Stagger and activation"),t("Нужны и порог отложенного урона, и подсветка отвара.","Requires both the damage threshold and brew activation."))]

    def mode(self,value):
        if not value or value=="PROC":
            return value,""
        if value.upper().startswith("!D"):
            return "!D",value[2:].removeprefix("=")
        if value.upper().startswith("D"):
            return "D",value[1:].removeprefix("=")
        if value.startswith("S"):
            return ("S+" if "+" in value else "S"),value[1:].split("+")[0]
        if value.startswith("!"):
            return "!",value[1:].removeprefix("=")
        return "id",value.removeprefix("=")

    def summary(self,row):
        t=self.a.t
        _,_,m,h,b=[v.get() for v in row]
        mode,value=self.mode(b)
        if mode=="!" and "@" in value:
            effect,seconds=value.split("@",1)
            value=effect+t(" ≈"," ≈")+seconds+t(" с"," s")
        title=next(text for code,text,_ in self.modes() if code==mode)
        parts=[title+(" ≥ "+value+"%" if mode.startswith("S") else " "+value)] if mode else []
        if m:
            parts.append(t("Мана","Mana")+" ≥ "+m+"%")
        if h:
            parts.append(t("Свет","Holy")+(" " if h.startswith("<") else " ≥ ")+h)
        return "  ·  ".join(parts) or title

    def editor(self,row):
        a,p,t=self.a,self.p,self.a.t
        if a.rules or a.busy:
            return
        top=tk.Toplevel(a.root,bg=p.card,padx=18,pady=14)
        top.title(t("Условия защиты","Defensive conditions"))
        top.transient(a.root)
        top.resizable(False,False)
        mode,value=self.mode(row[4].get())
        value,_,seconds=value.partition("@")
        duration=tk.StringVar(top,value=seconds)
        modes=self.modes()
        select=ttk.Combobox(top,values=[v[1] for v in modes],state="readonly",width=34,font=("Segoe UI",11))
        select.current(next(i for i,v in enumerate(modes) if v[0]==mode))
        select.pack(fill="x")
        helptext=self.label(top,"",p.dim)
        helptext.configure(wraplength=350,justify="left",height=4)
        helptext.pack(fill="x")
        arg,mana,holy=a.make_row([value,row[2].get(),row[3].get()])
        def field(name,var,tip):
            line=self.line(top)
            line.pack_configure(pady=4)
            label=self.label(line,name)
            label.pack(side="left")
            Tip(label,tip)
            self.entry(line,var,25 if var is arg else 12,tip).pack(side="right",ipady=4)
            return line,label
        extra,label=field("",arg,t("Полное название из /thp, ID бафа или порог пошатывания.","Full name from /thp, buff ID or stagger threshold."))
        timer,_=field(t("Если скрыт, сек","If hidden, sec"),duration,t("Длительность бафа в секундах, 1–999. Пусто для строгой проверки. Оценка не учитывает досрочное снятие или продление.","Buff duration in seconds, 1–999. Blank for strict checks. Estimates miss early removal or extensions."))
        mline,_=field(t("Мана ≥ %","Mana ≥ %"),mana,t("0–100. Пусто — любое значение.","0–100. Blank ignores mana."))
        field(t("Сила Света","Holy Power"),holy,t("3 — минимум три. <3 — меньше трёх при подтверждённой доступности. Пусто — без проверки.","3 means at least three. <3 requires fewer than three and confirmed usability. Blank ignores this."))
        error=self.label(top,t("Пустые поля игнорируются","Blank fields are ignored"),p.dim,9)
        error.pack(anchor="w",pady=8)
        def refresh(event=None):
            code,_,tip=modes[select.current()]
            helptext.configure(text=tip)
            if code in ("","PROC"):
                extra.pack_forget()
            else:
                label.configure(text=t("Порог, % HP","Threshold, % HP") if code.startswith("S") else t("ID или название","ID or name"))
                extra.pack(before=mline,fill="x",pady=4)
            if code=="!":
                timer.pack(before=mline,fill="x",pady=4)
            else:
                timer.pack_forget()
            if event:
                arg.set("")
                duration.set("")
        select.bind("<<ComboboxSelected>>",refresh)
        refresh()
        def accept(event=None):
            from main import Rules
            code=modes[select.current()][0]
            v=arg.get().strip()
            b=code if code in ("","PROC") else ("S"+v+"+PROC" if code=="S+" else ("" if code=="id" else code)+v)
            if code in ("id","!","D","!D") and not v.isdecimal():
                b=("" if code=="id" else code)+"="+v
            if code=="!" and duration.get().strip():
                b+="@"+duration.get().strip()
            vals=[mana.get().strip(),holy.get().strip(),b]
            try:
                if (code.startswith("S") and not v.isdecimal()) or "@" in v:
                    raise ValueError
                Rules([["F",80,*vals]])
            except ValueError:
                error.configure(text=t("Проверь название, ID, порог и ресурсы","Check name, ID, threshold and resources"))
                return
            for var,val in zip(row[2:],vals):
                var.set(val)
            top.destroy()
            a.redraw()
        buttons=self.line(top)
        self.btn(buttons,t("Применить","Apply"),accept,t("Обновить правило","Update rule"),True).pack(side="right")
        self.btn(buttons,t("Отмена","Cancel"),top.destroy,t("Закрыть без изменений","Discard changes")).pack(side="left")
        top.bind("<Escape>",lambda _:top.destroy())
        top.bind("<Return>",accept)
        top.grab_set()

    def rules(self):
        a,p=self.a,self.p
        t=a.t
        if self.table:
            a.fields=[w for w in a.fields if w not in self.controls]
            self.table.destroy()
        self.controls=[]
        self.cells=[]
        self.table=tk.Frame(self.rules_panel,bg=p.card)
        opts=dict(fill="x",pady=(4,7))
        children=self.rules_panel.winfo_children()
        if len(children)>2:
            opts["before"]=children[1]
        self.table.pack(**opts)
        columns=[34,102,82,300,130]
        for col,(text,x) in enumerate(zip(("#",t("Клавиша","Binding"),"HP ≤ %",t("Когда применять","When to use"),t("Порядок","Order")),columns)):
            if not a.rows: break
            w=self.label(self.table,text,p.dim,9)
            w.place(x=sum(columns[:col])+x//2,y=10,anchor="center")
        self.visible=max(1,len(a.rows))
        h=35*self.visible
        self.canvas=c=tk.Canvas(self.table,bg=p.card,width=sum(columns),height=h,bd=0,highlightthickness=0)
        c.pack(side="left",fill="x",expand=True,pady=(22 if a.rows else 0,0))
        self.scroll=scroll=ttk.Scrollbar(self.table,orient="vertical",command=c.yview)
        c.configure(yscrollcommand=scroll.set,scrollregion=(0,0,sum(columns),35*max(1,len(a.rows))),yscrollincrement=35)
        def wheel(e):
            c.yview_scroll(-1 if e.delta>0 else 1,"units")
            return "break"
        c.bind("<MouseWheel>",wheel)
        if not a.rows:
            c.create_text(324,16,fill=p.dim,text=t("Добавь защитную способность","Add a defensive ability"))
        tips=(t("Клавиша защиты, например 0, F6 или CTRL+G. Пустая строка отключена.","Defensive binding, e.g. 0, F6 or CTRL+G. Blank bindings are skipped."),
              t("Использовать при HP не выше этого процента, от 1 до 100.","Use at or below this health percentage, 1 to 100."),
              t("Минимум маны в процентах (0–100). Пусто — игнорировать.","Minimum mana percentage (0–100). Leave blank to ignore."),
              t("Число задаёт минимум. <3 означает 0–2 силы Света, только если игра подтверждает доступность способности.","Number = minimum. <3 requires 0–2 Holy Power and explicit spell usability."),
              t("ID бафа на себе или PROC для игровой подсветки срабатывания способности. Зелёная рамка — активен, оранжевая — отсутствует или скрыт. Сохрани профиль. При обновлении списка введи /reload и подключись снова.","Player buff ID or PROC for a spell activation overlay. Green border means active, orange means missing or hidden. Save the profile. After a list update, /reload and reconnect."))
        for i,row in enumerate(a.rows):
            y=i*35+17
            self.indicator(c,31,y,row[0],True)
            c.create_text(13,y,text=f"{i+1:02}",fill=p.accent,font=("Segoe UI",10,"bold"))
            cells=[]
            for j,var in enumerate(row[:2],1):
                w=self.entry(c,var,12,tips[j-1])
                w.bind("<MouseWheel>",wheel)
                w.bind("<FocusIn>",lambda e,k=i:self.reveal(k))
                c.create_window(sum(columns[:j])+columns[j]//2,y,window=w,width=columns[j]-18,height=27)
                cells.append(w)
            summary=self.summary(row)
            edit=self.btn(c,(summary if len(summary)<31 else summary[:28]+"…")+"   ▾",lambda r=row:self.editor(r),summary+"\n"+t("Нажми для изменения условий","Click to edit conditions"),small=True)
            c.create_window(sum(columns[:3])+columns[3]//2,y,window=edit,width=columns[3]-12,height=27)
            cells.append(edit)
            self.cells.append(cells)
            self.controls.extend(cells)
            for k,(text,op,tip) in enumerate((("↑",-1,t("Повысить приоритет","Move up")),("↓",1,t("Понизить приоритет","Move down")),("×","remove",t("Удалить правило","Delete rule")))):
                w=self.btn(c,text,lambda op=op,i=i:self.change(op,i),tip,small=True)
                w.bind("<MouseWheel>",wheel)
                w.bind("<FocusIn>",lambda e,k=i:self.reveal(k))
                c.create_window(sum(columns[:-1])+24+40*k,y,window=w,width=34,height=27)
                self.controls.append(w)
        a.fields.extend(self.controls)

    def reveal(self,index):
        top=round(self.canvas.yview()[0]*len(self.a.rows))
        if index<top or index>=top+self.visible:
            self.canvas.yview_moveto(index/len(self.a.rows))
