use super::*;
use crossterm::{Command, event::KeyEvent};
use ratatui::{backend::TestBackend, buffer::Buffer, layout::Rect, style::Modifier};
use std::{fs, path::Path};
use unicode_width::UnicodeWidthStr;

fn draw(terminal: &mut Terminal<TestBackend>, app: &mut App, start: Instant, ms: u64) -> Hits {
    let mut hits = Hits::default();
    terminal
        .draw(|frame| {
            hits = view::draw(frame, app, start + Duration::from_millis(ms), start);
            for cell in &frame.buffer_mut().content {
                assert!(
                    matches!(cell.fg, Color::Rgb(r,g,b) if r==g && g==b),
                    "{cell:?}"
                );
                assert!(matches!(cell.bg, BLACK | WHITE), "{cell:?}");
                assert_ne!(cell.fg, cell.bg, "{cell:?}");
                assert!(!cell.modifier.contains(Modifier::DIM), "{cell:?}");
            }
        })
        .unwrap();
    hits
}

fn screen_text(buf: &Buffer) -> String {
    let mut screen = String::new();
    for y in buf.area.y..buf.area.bottom() {
        let mut x = buf.area.x;
        while x < buf.area.right() {
            let symbol = buf[(x, y)].symbol();
            screen.push_str(symbol);
            x += symbol.width().max(1) as u16;
        }
        screen.push('\n');
    }
    screen
}

fn key(app: &mut App, code: KeyCode, modifiers: KeyModifiers) -> Option<Action> {
    app.handle(Event::Key(KeyEvent::new(code, modifiers)), &Hits::default())
}

fn click(app: &mut App, hits: &Hits, point: Position) -> Option<Action> {
    app.handle(
        Event::Mouse(MouseEvent {
            kind: MouseEventKind::Down(MouseButton::Left),
            column: point.x,
            row: point.y,
            modifiers: KeyModifiers::NONE,
        }),
        hits,
    )
}

#[test]
fn streams_are_dense_grayscale_and_leave_the_form_untouched() {
    use std::collections::BTreeSet;
    let mut terminal = Terminal::new(TestBackend::new(120, 36)).unwrap();
    let mut app = App::default();
    let start = Instant::now();
    draw(&mut terminal, &mut app, start, 0);
    let first = terminal.backend().buffer().clone();
    draw(&mut terminal, &mut app, start, 830);
    let next = terminal.backend().buffer();
    let mut symbols = BTreeSet::new();
    let mut shades = BTreeSet::new();
    let (mut available, mut occupied, mut moving) = (0, 0, 0);
    for y in 0..36 {
        for x in 0..120 {
            let cell = &first[(x, y)];
            if (21..99).contains(&x) && (7..29).contains(&y) {
                assert_eq!(cell, &next[(x, y)]);
                // The test backend skips the second column of a wide glyph.
                if first[(x - 1, y)].symbol().width() == 1 {
                    assert!(matches!(cell.fg, BLACK | WHITE));
                }
                continue;
            }
            available += 1;
            moving += usize::from(cell != &next[(x, y)]);
            if cell.symbol() == " " {
                continue;
            }
            occupied += 1;
            assert_eq!(cell.symbol().len(), 1);
            assert!(cell.symbol().as_bytes()[0].is_ascii_graphic());
            symbols.insert(cell.symbol());
            if let Color::Rgb(v, _, _) = cell.fg {
                shades.insert(v);
            }
        }
    }
    assert!(occupied > available / 2 && moving > available / 3);
    assert_eq!(symbols.len(), 94);
    assert!(shades.len() >= 8 && shades.contains(&255));
}

#[test]
fn streams_only_move_down_in_their_own_column() {
    let mut terminal = Terminal::new(TestBackend::new(120, 36)).unwrap();
    let mut app = App::default();
    let start = Instant::now();
    draw(&mut terminal, &mut app, start, 0);
    let first = terminal.backend().buffer().clone();
    draw(&mut terminal, &mut app, start, 1000);
    let next = terminal.backend().buffer();
    for x in 0..20 {
        assert!((4..=11).any(|step| (step..36).all(|y| first[(x, y - step)] == next[(x, y)])));
    }
}

#[test]
fn terminal_palette_sends_explicit_rgb_values() {
    force_color_output(true);
    let mut ansi = String::new();
    terminal_colors().write_ansi(&mut ansi).unwrap();
    assert_eq!(ansi, "\x1b[38;2;255;255;255;48;2;0;0;0m");
}

#[test]
fn form_renders_and_handles_clicks_and_keys() {
    let mut terminal = Terminal::new(TestBackend::new(100, 30)).unwrap();
    let mut app = App::default();
    let start = Instant::now();
    let hits = draw(&mut terminal, &mut app, start, 0);
    let text = screen_text(terminal.backend().buffer());
    for label in [
        "iPhone 蜂窝分析",
        "诊断文件",
        "输出报告",
        "程序所在目录",
        "开始生成",
    ] {
        assert!(text.contains(label), "missing {label}: {text}");
    }
    assert_eq!(hits.fields[0].bounds.height, 3);
    assert!(hits.fields[0].bounds.bottom() < hits.fields[1].bounds.y);
    assert!(hits.fields[1].bounds.bottom() < hits.buttons[0].0.y);
    assert_eq!(
        terminal.get_cursor_position().unwrap(),
        hits.fields[0].text.as_position()
    );
    let field_palette = |terminal: &Terminal<TestBackend>, index: usize| {
        let pos = hits.fields[index].text.as_position();
        let cell = &terminal.backend().buffer()[(pos.x, pos.y)];
        (cell.fg, cell.bg)
    };
    assert_eq!(field_palette(&terminal, 0), (BLACK, WHITE));
    assert_eq!(field_palette(&terminal, 1), (WHITE, BLACK));
    click(&mut app, &hits, hits.fields[1].text.as_position());
    assert_eq!(app.form.focus, 1);
    draw(&mut terminal, &mut app, start, 50);
    assert_eq!(field_palette(&terminal, 0), (WHITE, BLACK));
    assert_eq!(field_palette(&terminal, 1), (BLACK, WHITE));
    key(&mut app, KeyCode::Tab, KeyModifiers::SHIFT);
    assert_eq!(app.form.focus, 0);
    key(&mut app, KeyCode::BackTab, KeyModifiers::NONE);
    assert_eq!(app.form.focus, 2);
    key(&mut app, KeyCode::Tab, KeyModifiers::NONE);
    assert_eq!(app.form.focus, 0);
    assert_eq!(
        key(&mut app, KeyCode::Enter, KeyModifiers::NONE),
        Some(Action::Start)
    );
    assert_eq!(
        click(&mut app, &hits, hits.buttons[0].0.as_position()),
        Some(Action::Start)
    );
    assert_eq!(
        key(&mut app, KeyCode::Esc, KeyModifiers::NONE),
        Some(Action::Exit)
    );
}

#[test]
fn path_editor_preserves_wide_characters_and_grapheme_boundaries() {
    let mut app = App::default();
    let path = format!(r"C:\{}\诊断 文件.tar.gz", "很长的中文目录".repeat(36));
    app.handle(Event::Paste(path.clone()), &Hits::default());
    let field = &mut app.form.fields[0];
    let narrow = field.visible(15);
    assert!(narrow.text.ends_with("文件.tar.gz"));
    assert!(narrow.more_left && !narrow.more_right);
    assert!(narrow.cursor < 15);
    assert!(narrow.text.width() <= 15);
    let wider = field.visible(33);
    assert!(wider.text.width() > 15);

    key(&mut app, KeyCode::Home, KeyModifiers::NONE);
    let wide = app.form.fields[0].visible(14);
    assert!(wide.text.starts_with(r"C:\"));
    assert!(!wide.more_left && wide.more_right);
    assert!(wide.text.width() <= 14);
    let mut terminal = Terminal::new(TestBackend::new(25, 12)).unwrap();
    let hits = draw(&mut terminal, &mut app, Instant::now(), 0);
    let first = hits.fields[0].text.as_position();
    click(&mut app, &hits, Position::new(first.x + 4, first.y));
    key(&mut app, KeyCode::Backspace, KeyModifiers::NONE);
    assert_eq!(app.form.fields[0].text(), path.replacen('很', "", 1));
    key(&mut app, KeyCode::Delete, KeyModifiers::NONE);
    assert_eq!(app.form.fields[0].text(), path.replacen("很长", "", 1));
    key(&mut app, KeyCode::End, KeyModifiers::NONE);
    app.handle(Event::Paste("e\u{301}".into()), &Hits::default());
    key(&mut app, KeyCode::Left, KeyModifiers::NONE);
    key(&mut app, KeyCode::Right, KeyModifiers::NONE);
    key(&mut app, KeyCode::Backspace, KeyModifiers::NONE);
    assert!(app.form.fields[0].text().ends_with(".tar.gz"));

    let field = &mut app.form.fields[0];
    assert!(field.visible(12).more_left);
    field.home();
    let prefix = "新中文".repeat(150);
    field.insert(&prefix);
    assert!(field.text().starts_with(&prefix));
}

#[test]
fn pasted_shell_paths_validate_without_losing_the_form() {
    let dir = tempfile::tempdir().unwrap();
    let input = dir.path().join("中文 O'Neil 诊断.tar.gz");
    fs::write(&input, []).unwrap();
    let output = dir.path().join("中文 报告.HTML");
    let mut form = Form::default();
    let command = format!(
        "& '{}'\r\n",
        input.display().to_string().replace('\'', "''")
    );
    form.paste(&command);
    form.focus = 1;
    form.paste("not-a-report.txt");
    assert!(form.paths().is_none());
    assert_eq!(form.focus, 1);
    assert!(form.notice.as_deref().unwrap().contains(".html"));
    assert_eq!(form.fields[0].text(), command.trim_end());
    form.fields[1] = Editor::default();
    form.paste(&format!("\"{}\"", output.display()));
    assert_eq!(form.paths(), Some((input, output)));
    form.paste("one\r\ntwo");
    assert!(form.notice.as_deref().unwrap().contains("一条"));
}

fn sample_report() -> Report {
    Report {
        path: PathBuf::from(r"C:\本地报告\合成 示例.html"),
        records: 68,
    }
}

#[test]
fn each_phase_renders_inside_small_and_resized_windows() {
    let start = Instant::now();
    for (width, height) in [
        (1, 1),
        (21, 5),
        (19, 8),
        (18, 12),
        (26, 11),
        (42, 15),
        (80, 24),
        (120, 34),
    ] {
        let mut terminal = Terminal::new(TestBackend::new(80, 24)).unwrap();
        let mut app = App::default();
        app.form.paste(&"测试目录".repeat(40));
        terminal.backend_mut().resize(width, height);
        let hits = draw(&mut terminal, &mut app, start, 100);
        let screen = Rect::new(0, 0, width, height);
        for field in hits.fields.iter().filter(|f| !f.bounds.is_empty()) {
            assert_eq!(screen.intersection(field.bounds), field.bounds);
            assert_eq!(field.bounds.intersection(field.text), field.text);
        }
        let mut run = RunProgress::new();
        run.started = start;
        app.phase = Phase::Running(run);
        draw(&mut terminal, &mut app, start, 200);
        app.update(Progress::Started(Stage::Cleanup));
        app.finish(Err(anyhow!("合成错误：报告未写出")));
        draw(&mut terminal, &mut app, start, 300);
        let mut run = RunProgress::new();
        run.started = start;
        app.phase = Phase::Running(run);
        app.finish(Ok(sample_report()));
        draw(&mut terminal, &mut app, start, 400);
        if (width, height) != (1, 1) {
            let text = screen_text(terminal.backend().buffer());
            assert!(text.contains("共分析出 68 条数据"));
        }
    }
}

#[test]
fn progress_and_animation_track_the_real_run() {
    let start = Instant::now();
    let mut terminal = Terminal::new(TestBackend::new(110, 34)).unwrap();
    let mut app = App::default();
    let mut run = RunProgress::new();
    run.started = start;
    app.phase = Phase::Running(run);
    app.update(Progress::ArchiveBytes {
        read: 1_048_576,
        size: 2_097_152,
    });
    draw(&mut terminal, &mut app, start, 200);
    let first = terminal.backend().buffer().clone();
    let text = screen_text(&first);
    assert!(text.contains("8%"));
    assert!(text.contains("[====="));
    assert!(text.contains("已读归档 1.0 / 2.0 MiB"));
    draw(&mut terminal, &mut app, start, 760);
    let second = terminal.backend().buffer();
    assert!((0..second.area.height).any(|y| (0..12).any(|x| first[(x, y)] != second[(x, y)])));

    app.update(Progress::Started(Stage::Write));
    draw(&mut terminal, &mut app, start, 1000);
    let text = screen_text(terminal.backend().buffer());
    assert!(text.contains("83%") && !text.contains("100%"));
    assert!(text.contains("06 处理中 写出 HTML 报告"));
    assert_eq!(key(&mut app, KeyCode::Esc, KeyModifiers::NONE), None);
    app.finish(Err(anyhow!("输出目录无法写入")));
    let hits = draw(&mut terminal, &mut app, start, 1001);
    let text = screen_text(terminal.backend().buffer());
    assert!(text.contains("06 错误   写出 HTML 报告"));
    assert!(text.contains("输出目录无法写入") && !text.contains("100%"));
    assert_eq!(
        click(&mut app, &hits, hits.buttons[0].0.as_position()),
        Some(Action::Again)
    );
    assert_eq!(
        key(&mut app, KeyCode::Esc, KeyModifiers::NONE),
        Some(Action::Again)
    );

    app.phase = Phase::Running(RunProgress::new());
    app.finish(Ok(sample_report()));
    let hits = draw(&mut terminal, &mut app, start, 1002);
    let text = screen_text(terminal.backend().buffer());
    assert!(text.contains("报告已生成") && text.contains("合成 示例.html"));
    assert!(text.lines().any(|line| line.contains("共分析出 68 条数据")));
    for old_stat in [
        "信号测量",
        "服务快照",
        "吞吐区间",
        "峰值",
        "Mbps",
        "100%",
        "已用时",
    ] {
        assert!(!text.contains(old_stat));
    }
    let (open, _) = hits.buttons[0];
    let (again, _) = hits.buttons[1];
    assert_eq!(terminal.backend().buffer()[(open.x, open.y)].bg, WHITE);
    assert_eq!(terminal.backend().buffer()[(again.x, again.y)].bg, BLACK);
    assert_eq!(
        click(&mut app, &hits, hits.buttons[0].0.as_position()),
        Some(Action::Open)
    );
    key(&mut app, KeyCode::Right, KeyModifiers::NONE);
    draw(&mut terminal, &mut app, start, 1050);
    assert_eq!(terminal.backend().buffer()[(open.x, open.y)].bg, BLACK);
    assert_eq!(terminal.backend().buffer()[(again.x, again.y)].bg, WHITE);
    assert_eq!(
        key(&mut app, KeyCode::Enter, KeyModifiers::NONE),
        Some(Action::Again)
    );
}

#[test]
fn optional_synthetic_screen_snapshots() {
    if std::env::var_os("ANALYZER_TUI_SNAPSHOTS").is_none() {
        return;
    }
    let mut terminal = Terminal::new(TestBackend::new(108, 32)).unwrap();
    let mut app = App::default();
    let start = Instant::now();
    app.form.paste(r"C:\合成样本\iPhone 诊断报告.tar.gz");
    let folder = Path::new("target").join("tui-snapshots");
    fs::create_dir_all(&folder).unwrap();
    draw(&mut terminal, &mut app, start, 900);
    fs::write(
        folder.join("01-form.txt"),
        screen_text(terminal.backend().buffer()),
    )
    .unwrap();
    let mut run = RunProgress::new();
    run.started = start;
    app.phase = Phase::Running(run);
    app.update(Progress::Started(Stage::UnifiedLogs));
    draw(&mut terminal, &mut app, start, 4200);
    fs::write(
        folder.join("02-running.txt"),
        screen_text(terminal.backend().buffer()),
    )
    .unwrap();
    app.finish(Ok(sample_report()));
    draw(&mut terminal, &mut app, start, 5200);
    fs::write(
        folder.join("03-complete.txt"),
        screen_text(terminal.backend().buffer()),
    )
    .unwrap();
    let mut run = RunProgress::new();
    run.started = start;
    app.phase = Phase::Running(run);
    app.update(Progress::Started(Stage::Write));
    app.finish(Err(anyhow!("无法在输出目录创建文件")));
    draw(&mut terminal, &mut app, start, 5800);
    fs::write(
        folder.join("04-failed.txt"),
        screen_text(terminal.backend().buffer()),
    )
    .unwrap();
}
