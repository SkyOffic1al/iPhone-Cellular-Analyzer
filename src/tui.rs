mod editor;
mod view;

use crate::report::{self, Progress, Report, Stage};
use anyhow::{Result, anyhow, ensure};
use crossterm::{
    cursor::Show,
    event::{
        self, DisableMouseCapture, EnableMouseCapture, Event, KeyCode, KeyEvent, KeyEventKind,
        KeyModifiers, MouseButton, MouseEvent, MouseEventKind,
    },
    execute, queue,
    style::{Colors, ResetColor, SetColors, force_color_output},
    terminal::{self, EnterAlternateScreen, LeaveAlternateScreen},
};
use editor::Editor;
use ratatui::{Terminal, backend::CrosstermBackend, layout::Position, style::Color};
use std::{
    io::{self, IsTerminal, Stdout, Write},
    path::PathBuf,
    sync::mpsc::{self, Receiver},
    thread::{self, ScopedJoinHandle},
    time::{Duration, Instant},
};
use view::Hits;

const FRAME_TIME: Duration = Duration::from_millis(83);
const BLACK: Color = Color::Rgb(0, 0, 0);
const WHITE: Color = Color::Rgb(255, 255, 255);

fn supports_ansi() -> bool {
    #[cfg(windows)]
    return crossterm::ansi_support::supports_ansi();
    #[cfg(not(windows))]
    return std::env::var("TERM").as_deref() != Ok("dumb");
}

fn terminal_colors() -> SetColors {
    SetColors(Colors::new(WHITE.into(), BLACK.into()))
}

pub struct TextPalette<W: Write>(Option<W>);

impl<W: Write + IsTerminal> TextPalette<W> {
    pub fn apply(mut stream: W) -> Self {
        if stream.is_terminal() && supports_ansi() {
            force_color_output(true);
            if execute!(stream, terminal_colors()).is_ok() {
                return Self(Some(stream));
            }
        }
        Self(None)
    }
}

impl<W: Write> Drop for TextPalette<W> {
    fn drop(&mut self) {
        if let Some(stream) = &mut self.0 {
            let _ = execute!(stream, ResetColor);
        }
    }
}

#[derive(Default)]
struct Screen {
    raw: bool,
    alternate: bool,
    mouse: bool,
    #[cfg(not(windows))]
    paste: bool,
}

type Console = Terminal<CrosstermBackend<Stdout>>;

impl Screen {
    fn open() -> io::Result<(Self, Console)> {
        terminal::size()?;
        let mut guard = Self::default();
        terminal::enable_raw_mode()?;
        guard.raw = true;
        guard.alternate = true;
        force_color_output(true);
        execute!(io::stdout(), EnterAlternateScreen, terminal_colors())?;
        guard.mouse = true;
        let _ = execute!(io::stdout(), EnableMouseCapture);
        // On Windows Crossterm reads native console events. Hosts can inject paths as
        // text, and keys forwarded to this application can use the native clipboard.
        #[cfg(not(windows))]
        {
            guard.paste = true;
            let _ = execute!(io::stdout(), event::EnableBracketedPaste);
        }
        let mut console = Terminal::new(CrosstermBackend::new(io::stdout()))?;
        console.clear()?;
        Ok((guard, console))
    }
}

impl Drop for Screen {
    fn drop(&mut self) {
        let mut out = io::stdout();
        #[cfg(not(windows))]
        if self.paste {
            let _ = execute!(out, event::DisableBracketedPaste);
        }
        if self.mouse {
            let _ = execute!(out, DisableMouseCapture);
        }
        if self.alternate {
            let _ = execute!(out, LeaveAlternateScreen);
            let _ = execute!(out, ResetColor);
            let _ = execute!(out, Show);
        }
        if self.raw {
            let _ = terminal::disable_raw_mode();
        }
    }
}

pub fn run() -> Result<bool> {
    if !io::stdin().is_terminal() || !io::stdout().is_terminal() || !supports_ansi() {
        return Ok(false);
    }
    let Ok((screen, console)) = Screen::open() else {
        return Ok(false);
    };
    thread::scope(move |scope| {
        let _screen = screen;
        run_loop(console, scope)
    })?;
    Ok(true)
}

struct Worker<'scope> {
    updates: Receiver<Progress>,
    handle: ScopedJoinHandle<'scope, Result<Report>>,
}

fn run_loop<'scope>(mut console: Console, scope: &'scope thread::Scope<'scope, '_>) -> Result<()> {
    let mut app = App::default();
    let mut worker: Option<Worker<'_>> = None;
    let mut hits = Hits::default();
    let start = Instant::now();
    let mut next_frame = start;
    let mut redraw = true;

    loop {
        if let Some(job) = &worker {
            job.updates.try_iter().for_each(|update| app.update(update));
            if job.handle.is_finished() {
                let job = worker.take().unwrap();
                let result = match job.handle.join() {
                    Ok(result) => result,
                    Err(_) => {
                        // A panic hook may have printed over the alternate screen.
                        queue!(console.backend_mut(), terminal_colors())?;
                        console.clear()?;
                        Err(anyhow!("分析线程异常结束"))
                    }
                };
                job.updates.try_iter().for_each(|update| app.update(update));
                app.finish(result);
                redraw = true;
            }
        }

        let now = Instant::now();
        if redraw || now >= next_frame {
            // Use black if Ratatui clears the screen while adjusting to a resize.
            queue!(console.backend_mut(), terminal_colors())?;
            console.draw(|frame| hits = view::draw(frame, &mut app, now, start))?;
            next_frame = now + FRAME_TIME;
            redraw = false;
        }

        if !event::poll(next_frame.saturating_duration_since(Instant::now()))? {
            continue;
        }
        let event = event::read()?;
        redraw = matches!(event, Event::Resize(_, _));
        let action = app.handle(event, &hits);
        redraw |= action.is_some();
        match action {
            Some(Action::Exit) => return Ok(()),
            Some(Action::Again) => {
                app.phase = Phase::Form;
                app.form.focus = 0;
                app.form.notice = None;
            }
            Some(Action::Open) => {
                if let Phase::Done(done) = &mut app.phase {
                    done.notice = crate::open_report(&done.report.path)
                        .err()
                        .map(|e| format!("无法打开报告：{e}"));
                }
            }
            Some(Action::Start) => {
                if let Some((input, output)) = app.form.paths() {
                    let (send, updates) = mpsc::channel();
                    match thread::Builder::new()
                        .name("report-worker".into())
                        .spawn_scoped(scope, move || {
                            report::generate(&input, output, |progress| {
                                let _ = send.send(progress);
                            })
                        }) {
                        Ok(handle) => {
                            worker = Some(Worker { updates, handle });
                            app.phase = Phase::Running(RunProgress::new());
                        }
                        Err(e) => app.form.notice = Some(format!("无法启动分析：{e}")),
                    }
                }
            }
            None => {}
        }
    }
}

#[derive(Default)]
struct Form {
    fields: [Editor; 2],
    focus: usize,
    notice: Option<String>,
}

impl Form {
    fn paths(&mut self) -> Option<(PathBuf, PathBuf)> {
        self.notice = None;
        let source = report::path_from_text(self.fields[0].text());
        let input = PathBuf::from(&source);
        let input_check = (|| {
            ensure!(
                source
                    .get(source.len().saturating_sub(7)..)
                    .is_some_and(|end| end.eq_ignore_ascii_case(".tar.gz")),
                "请选择一个 .tar.gz 诊断包"
            );
            report::validate_input(&input)
        })();
        if let Err(e) = input_check {
            self.focus = 0;
            self.notice = Some(format!("{e:#}"));
            return None;
        }
        let target = PathBuf::from(report::path_from_text(self.fields[1].text()));
        match report::validate_output(&target) {
            Ok(output) => Some((input, output)),
            Err(e) => {
                self.focus = 1;
                self.notice = Some(format!("{e:#}"));
                None
            }
        }
    }

    fn paste(&mut self, text: &str) {
        let Some(field) = self.fields.get_mut(self.focus) else {
            return;
        };
        let text = text.trim_end_matches(['\r', '\n']);
        if text.contains(['\r', '\n', '\t', '\0']) {
            self.notice = Some("请一次粘贴一条文件路径".into());
        } else if field.insert(text) {
            self.notice = None;
        }
    }
}

#[cfg(windows)]
fn read_clipboard() -> Result<String> {
    use clipboard_win::{Clipboard, formats, get};

    let _clipboard = Clipboard::new_attempts(3).map_err(|_| anyhow!("剪贴板暂不可用"))?;
    if let Ok(files) = get::<Vec<String>, _>(formats::FileList)
        && !files.is_empty()
    {
        ensure!(files.len() == 1, "请一次复制一个文件");
        return Ok(files.into_iter().next().unwrap());
    }
    get(formats::Unicode).map_err(|_| anyhow!("剪贴板中没有文件或文本路径"))
}

#[cfg(not(windows))]
fn read_clipboard() -> Result<String> {
    Err(anyhow!("请使用终端的粘贴快捷键"))
}

struct RunProgress {
    started: Instant,
    stage: Stage,
    archive: Option<(u64, u64)>,
}

impl RunProgress {
    fn new() -> Self {
        Self {
            started: Instant::now(),
            stage: Stage::Archive,
            archive: None,
        }
    }

    fn ratio(&self) -> f64 {
        // Byte reads can finish before the gzip trailer and archive checks do.
        let archive_fraction = self
            .archive
            .filter(|&(_, size)| size > 0)
            .map_or(0.0, |(read, size)| (read as f64 / size as f64).min(0.99));
        let complete = if self.stage == Stage::Archive {
            archive_fraction
        } else {
            self.stage as usize as f64
        };
        complete / Stage::ALL.len() as f64
    }
}

struct Done {
    report: Report,
    focus: usize,
    notice: Option<String>,
}

struct Failure {
    run: RunProgress,
    elapsed: Duration,
    error: String,
    focus: usize,
}

#[derive(Default)]
enum Phase {
    #[default]
    Form,
    Running(RunProgress),
    Done(Done),
    Failed(Failure),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Action {
    Start,
    Open,
    Again,
    Exit,
}

const DONE_ACTIONS: [Action; 3] = [Action::Open, Action::Again, Action::Exit];
const FAILED_ACTIONS: [Action; 2] = [Action::Again, Action::Exit];

#[derive(Default)]
struct App {
    form: Form,
    phase: Phase,
}

impl App {
    fn update(&mut self, progress: Progress) {
        if let Phase::Running(run) = &mut self.phase {
            match progress {
                Progress::Started(stage) => run.stage = stage,
                Progress::ArchiveBytes { read, size } => run.archive = Some((read, size)),
            }
        }
    }

    fn finish(&mut self, result: Result<Report>) {
        let Phase::Running(run) = std::mem::take(&mut self.phase) else {
            unreachable!("analysis result without an active run");
        };
        let elapsed = run.started.elapsed();
        self.phase = match result {
            Ok(report) => Phase::Done(Done {
                report,
                focus: 0,
                notice: None,
            }),
            Err(error) => Phase::Failed(Failure {
                run,
                elapsed,
                error: format!("{error:#}"),
                focus: 0,
            }),
        };
    }

    fn handle(&mut self, event: Event, hits: &Hits) -> Option<Action> {
        match event {
            Event::Key(key) if key.kind != KeyEventKind::Release => self.key(key),
            Event::Paste(text) if matches!(self.phase, Phase::Form) => {
                self.form.paste(&text);
                None
            }
            Event::Mouse(mouse) if mouse.kind == MouseEventKind::Down(MouseButton::Left) => {
                self.click(mouse, hits)
            }
            _ => None,
        }
    }

    fn click(&mut self, mouse: MouseEvent, hits: &Hits) -> Option<Action> {
        let point = Position::new(mouse.column, mouse.row);
        if matches!(self.phase, Phase::Form) {
            for (idx, field) in hits.fields.iter().enumerate() {
                if field.bounds.contains(point) {
                    self.form.focus = idx;
                    self.form.fields[idx]
                        .click(point.x.saturating_sub(field.text.x), field.text.width);
                    return None;
                }
            }
        }
        hits.buttons
            .iter()
            .find(|(area, _)| area.contains(point))
            .map(|&(_, action)| action)
    }

    fn key(&mut self, key: KeyEvent) -> Option<Action> {
        let control = key.modifiers.contains(KeyModifiers::CONTROL);
        if matches!(self.phase, Phase::Running(_)) {
            return None;
        }
        if key.code == KeyCode::Esc || (control && matches!(key.code, KeyCode::Char('c' | 'C'))) {
            let action = if matches!(self.phase, Phase::Failed(_)) {
                Action::Again
            } else {
                Action::Exit
            };
            return Some(action);
        }
        match &mut self.phase {
            Phase::Form => self.form_key(key),
            Phase::Done(done) => choice_key(&mut done.focus, &DONE_ACTIONS, key),
            Phase::Failed(failure) => choice_key(&mut failure.focus, &FAILED_ACTIONS, key),
            Phase::Running(_) => unreachable!(),
        }
    }

    fn form_key(&mut self, key: KeyEvent) -> Option<Action> {
        let control = key.modifiers.contains(KeyModifiers::CONTROL);
        let shift = key.modifiers.contains(KeyModifiers::SHIFT);
        let alt = key.modifiers.contains(KeyModifiers::ALT);
        match key.code {
            KeyCode::BackTab | KeyCode::Up => self.form.focus = (self.form.focus + 2) % 3,
            KeyCode::Tab if shift => self.form.focus = (self.form.focus + 2) % 3,
            KeyCode::Tab | KeyCode::Down => self.form.focus = (self.form.focus + 1) % 3,
            KeyCode::Enter if key.kind == KeyEventKind::Press => return Some(Action::Start),
            KeyCode::Char(' ') if self.form.focus == 2 && key.kind == KeyEventKind::Press => {
                return Some(Action::Start);
            }
            KeyCode::Char('v' | 'V') if control && self.form.focus < 2 => {
                self.paste_clipboard();
            }
            KeyCode::Insert if shift && self.form.focus < 2 => self.paste_clipboard(),
            code => {
                let field = self.form.fields.get_mut(self.form.focus)?;
                match code {
                    KeyCode::Left => field.left(),
                    KeyCode::Right => field.right(),
                    KeyCode::Home => field.home(),
                    KeyCode::End => field.end(),
                    KeyCode::Delete if field.delete() => self.form.notice = None,
                    KeyCode::Backspace if field.backspace() => self.form.notice = None,
                    KeyCode::Char(c) if (!control || alt) && !c.is_control() => {
                        let mut buf = [0; 4];
                        field.insert(c.encode_utf8(&mut buf));
                        self.form.notice = None;
                    }
                    _ => {}
                }
            }
        }
        None
    }

    fn paste_clipboard(&mut self) {
        match read_clipboard() {
            Ok(text) => {
                self.form.paste(&text);
            }
            Err(e) => self.form.notice = Some(e.to_string()),
        }
    }
}

fn choice_key(focus: &mut usize, choices: &[Action], key: KeyEvent) -> Option<Action> {
    match key.code {
        KeyCode::Left | KeyCode::Up | KeyCode::BackTab => {
            *focus = (*focus + choices.len() - 1) % choices.len();
        }
        KeyCode::Tab if key.modifiers.contains(KeyModifiers::SHIFT) => {
            *focus = (*focus + choices.len() - 1) % choices.len();
        }
        KeyCode::Right | KeyCode::Down | KeyCode::Tab => *focus = (*focus + 1) % choices.len(),
        KeyCode::Enter | KeyCode::Char(' ') if key.kind == KeyEventKind::Press => {
            return Some(choices[*focus]);
        }
        _ => {}
    }
    None
}

#[cfg(test)]
mod tests;
