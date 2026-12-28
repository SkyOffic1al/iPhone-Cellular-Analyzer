use super::{
    Action, App, BLACK, DONE_ACTIONS, Done, FAILED_ACTIONS, Form, Phase, RunProgress, Stage, WHITE,
};
use crate::APP_NAME;
use ratatui::{
    Frame,
    buffer::Buffer,
    layout::{Position, Rect},
    style::{Color, Modifier, Style},
    symbols::border,
    text::{Line, Span},
    widgets::{Block, Borders, Paragraph, Wrap},
};
use std::time::{Duration, Instant};
use unicode_width::UnicodeWidthStr;

const NORMAL: Style = Style::new()
    .fg(WHITE)
    .bg(BLACK)
    .remove_modifier(Modifier::BOLD);
const INVERSE: Style = Style::new().fg(BLACK).bg(WHITE);
const EMPHASIS: Style = NORMAL.add_modifier(Modifier::BOLD);
const BADGE: Style = INVERSE.add_modifier(Modifier::BOLD);
const PLAIN: Style = Style::new();

// ASCII borders and falling glyphs are always single column. Only text needs
// Unicode display-width handling by Ratatui and the path editor.
const OUTLINE: border::Set = border::Set {
    top_left: "+",
    top_right: "+",
    bottom_left: "+",
    bottom_right: "+",
    vertical_left: "|",
    vertical_right: "|",
    horizontal_top: "-",
    horizontal_bottom: "-",
};

const ACTIVE_OUTLINE: border::Set = border::Set {
    horizontal_top: "=",
    horizontal_bottom: "=",
    ..OUTLINE
};

#[derive(Default)]
pub(super) struct FieldHit {
    pub bounds: Rect,
    pub text: Rect,
}

#[derive(Default)]
pub(super) struct Hits {
    pub fields: [FieldHit; 2],
    pub buttons: Vec<(Rect, Action)>,
}

pub(super) fn draw(frame: &mut Frame, app: &mut App, now: Instant, start: Instant) -> Hits {
    let area = frame.area();
    let width = (area.width - (area.width.saturating_sub(32) / 3).min(12)).min(76);
    let max_height = match app.phase {
        Phase::Form | Phase::Failed(_) => 20,
        Phase::Running(_) => 18,
        Phase::Done(_) => 15,
    };
    let height = (area.height - (area.height.saturating_sub(16) / 2).min(4)).min(max_height);
    let panel = Rect::new(
        area.x + (area.width - width) / 2,
        area.y + (area.height - height) / 2,
        width,
        height,
    );
    draw_streams(frame.buffer_mut(), area, panel, now.duration_since(start));

    let summary_width = match &app.phase {
        Phase::Done(done) => done.report.summary().width() as u16,
        _ => 0,
    };
    let show_border = width >= 16 && height >= 11 && width - 2 >= summary_width;
    let edge = if show_border {
        Borders::ALL
    } else {
        Borders::NONE
    };
    let block = Block::default()
        .borders(edge)
        .border_set(OUTLINE)
        .style(NORMAL);
    let block = if width >= 35 && show_border {
        block.title(Span::styled(" OFFLINE / iOS DIAGNOSTICS ", EMPHASIS))
    } else {
        block
    };
    let core = block.inner(panel);
    frame.render_widget(block, panel);
    let padding = match core.width {
        54.. => 2,
        30.. => 1,
        _ => 0,
    }
    .min(core.width.saturating_sub(summary_width) / 2);
    let body = Rect::new(
        core.x + padding,
        core.y,
        core.width - 2 * padding,
        core.height,
    );
    let hits = match &mut app.phase {
        _ if body.width < 14 || body.height < 5 => {
            text(frame, row(body, 0), "请放大窗口", PLAIN);
            Hits::default()
        }
        Phase::Form => form(frame, body, &mut app.form),
        Phase::Running(run) => progress(frame, body, run, now.duration_since(run.started), None),
        Phase::Failed(failure) => progress(
            frame,
            body,
            &failure.run,
            failure.elapsed,
            Some((&failure.error, failure.focus)),
        ),
        Phase::Done(done) => completed(frame, body, done),
    };

    // Ratatui resets continuation cells behind wide glyphs. Set an explicit
    // palette there too; the lead cell still determines how the glyph is drawn.
    for cell in &mut frame.buffer_mut().content {
        if cell.fg == Color::Reset {
            cell.fg = WHITE;
        }
        if cell.bg == Color::Reset {
            cell.bg = BLACK;
        }
    }
    hits
}

fn form(frame: &mut Frame, body: Rect, form: &mut Form) -> Hits {
    let roomy = body.height >= 16;
    let boxed = body.height >= 9;
    let title_y = u16::from(roomy);
    let title = if usize::from(body.width) >= APP_NAME.width() {
        APP_NAME
    } else {
        "蜂窝分析"
    };
    text(frame, row(body, title_y), title, EMPHASIS);
    if roomy {
        text(
            frame,
            row(body, 2),
            "在本机读取 iPhone 诊断包，生成可离线打开的 HTML 报告。",
            PLAIN,
        );
    }
    let field_top = if roomy { 4 } else { 1 };
    let field_height = if boxed { 3 } else { 1 };
    let gap = u16::from(roomy);
    let mut hits = Hits::default();
    for (index, (label, placeholder)) in [
        ("诊断文件  .tar.gz", "输入 / 粘贴路径，或拖入文件"),
        ("输出报告  .html（可选）", "留空：保存到程序所在目录"),
    ]
    .into_iter()
    .enumerate()
    {
        let index_y = field_top + index as u16 * (field_height + gap);
        let bounds = rows(body, index_y, field_height);
        let focused = form.focus == index;
        let field_style = if focused { INVERSE } else { NORMAL };
        let input_area = if boxed {
            let label = match (body.width, index) {
                (..22, 0) => "诊断文件",
                (..29, 1) => "输出 .html",
                _ => label,
            };
            let field = Block::bordered()
                .border_set(if focused { ACTIVE_OUTLINE } else { OUTLINE })
                .style(field_style)
                .title(Span::styled(
                    format!(" {label} "),
                    if focused { BADGE } else { NORMAL },
                ));
            let inner = field.inner(bounds);
            frame.render_widget(field, bounds);
            Rect::new(inner.x + 1, inner.y, inner.width - 2, inner.height)
        } else {
            frame.buffer_mut().set_style(bounds, field_style);
            let tag = if index == 0 { "诊断 " } else { "输出 " };
            text(frame, bounds, tag, if focused { BADGE } else { NORMAL });
            Rect::new(bounds.x + 5, bounds.y, bounds.width - 5, 1)
        };
        let editor = &mut form.fields[index];
        let empty = editor.text().is_empty();
        let visible = editor.visible(input_area.width);
        let placeholder = if !boxed && index == 1 {
            "可留空"
        } else {
            placeholder
        };
        let input = if empty { placeholder } else { visible.text };
        text(frame, input_area, input, field_style);
        if boxed {
            if visible.more_left {
                frame.buffer_mut()[(input_area.x - 1, input_area.y)].set_symbol("<");
            }
            if visible.more_right {
                frame.buffer_mut()[(input_area.right(), input_area.y)].set_symbol(">");
            }
        }
        if focused {
            frame.set_cursor_position((input_area.x + visible.cursor, input_area.y));
        }
        hits.fields[index] = FieldHit {
            bounds,
            text: input_area,
        };
    }

    let footer_height = if roomy { 3 } else { 1 };
    let button_y = body.height - footer_height;
    let notice_y = field_top + field_height * 2 + gap;
    let notice = form.notice.as_deref();
    if boxed {
        if let Some(notice) = notice {
            message(
                frame,
                rows(body, notice_y, button_y - notice_y),
                &format!("! {notice}"),
                EMPHASIS,
            );
        } else if roomy {
            text(
                frame,
                row(body, notice_y),
                "输出留空时，报告保存在程序所在目录。已有文件不会覆盖。",
                PLAIN,
            );
        } else if body.width >= 30 {
            text(
                frame,
                row(body, notice_y),
                "Tab 切换 / Enter 生成 / Esc 退出",
                PLAIN,
            );
        }
    }
    let button_y = if boxed { button_y } else { 3 };
    buttons(
        frame,
        row(body, button_y),
        &[Action::Start],
        (form.focus == 2).then_some(0),
        &mut hits,
    );
    if roomy {
        text(
            frame,
            row(body, button_y + 2),
            if cfg!(windows) {
                "Tab 切换   Enter 生成   Ctrl+V 粘贴   Esc 退出"
            } else {
                "Tab 切换   Enter 生成   使用终端粘贴   Esc 退出"
            },
            PLAIN,
        );
    } else if !boxed {
        if let Some(notice) = notice {
            message(
                frame,
                rows(body, 4, body.height - 4),
                &format!("! {notice}"),
                EMPHASIS,
            );
        } else {
            text(frame, row(body, 4), "Tab / Enter / Esc", PLAIN);
        }
    }
    hits
}

fn progress(
    frame: &mut Frame,
    body: Rect,
    run: &RunProgress,
    elapsed: Duration,
    failure: Option<(&str, usize)>,
) -> Hits {
    let mut hits = Hits::default();
    let title_y = u16::from(body.height >= 16);
    let title = if failure.is_some() {
        "分析失败"
    } else {
        "正在生成报告"
    };
    let title_style = if failure.is_some() { BADGE } else { EMPHASIS };
    text(frame, row(body, title_y), title, title_style);
    meter(frame, body, title_y + 1, run.ratio(), elapsed);

    let task_y = title_y + 3 + u16::from(body.height >= 13);
    let reserve = if failure.is_some() {
        if body.height >= 14 { 4 } else { 2 }
    } else {
        1
    };
    let available = (body.height - reserve).saturating_sub(task_y);
    let active = run.stage as usize;
    let task_count = Stage::ALL.len();
    let shown = match (available as usize, body.width) {
        (6.., _) => task_count,
        (3.., 42..) => task_count,
        (n, _) => n.min(task_count),
    };
    let first = (active + 1).saturating_sub(shown).min(task_count - shown);
    let two_columns = shown > available as usize;
    let stride = if two_columns { 3 } else { task_count };
    for index in first..first + shown {
        let stage = Stage::ALL[index];
        let id = index - first;
        let flags = match index.cmp(&active) {
            std::cmp::Ordering::Less => "完成  ",
            std::cmp::Ordering::Equal if failure.is_some() => "错误  ",
            std::cmp::Ordering::Equal => "处理中",
            std::cmp::Ordering::Greater => "等待  ",
        };
        let mut task = row(body, task_y + (id % stride) as u16);
        if two_columns {
            let half = (task.width - 2) / 2;
            task.x += (id / stride) as u16 * (half + 2);
            task.width = half;
        }
        let label = if task.width >= 33 {
            stage.label()
        } else {
            short_stage(stage)
        };
        let line = Line::from(vec![
            Span::raw(format!("{:02} ", index + 1)),
            Span::styled(flags, if index == active { BADGE } else { PLAIN }),
            Span::raw(" "),
            Span::raw(label),
        ]);
        frame.render_widget(Paragraph::new(line), task);
    }

    let footer = body.height - 1;
    if let Some((error, focus)) = failure {
        let err_y = body.height - reserve;
        message(
            frame,
            rows(body, err_y, footer - err_y),
            &format!("! {error}"),
            EMPHASIS,
        );
        buttons(
            frame,
            row(body, footer),
            &FAILED_ACTIONS,
            Some(focus),
            &mut hits,
        );
    } else if run.stage == Stage::Archive
        && let Some((read, size)) = run.archive
    {
        const MIB: f64 = 1_048_576.0;
        let detail = format!(
            "已读归档 {:.1} / {:.1} MiB",
            read as f64 / MIB,
            size as f64 / MIB
        );
        text(frame, row(body, footer), detail, PLAIN);
    } else if shown > 0 && body.width >= 26 {
        text(
            frame,
            row(body, footer),
            "正在本地处理，请等待分析结束。",
            PLAIN,
        );
    } else {
        text(frame, row(body, footer), short_stage(run.stage), EMPHASIS);
    }
    hits
}

fn short_stage(stage: Stage) -> &'static str {
    match stage {
        Stage::Archive => "归档校验",
        Stage::Interfaces => "网络接口",
        Stage::Powerlog => "Powerlog",
        Stage::UnifiedLogs => "统一日志",
        Stage::Cleanup => "记录整理",
        Stage::Write => "写出 HTML",
    }
}

fn completed(frame: &mut Frame, body: Rect, done: &Done) -> Hits {
    let mut hits = Hits::default();
    let roomy = body.height >= 10;
    let top = u16::from(roomy);
    text(frame, row(body, top), "报告已生成", BADGE);
    let summary_y = top + 1 + u16::from(roomy);
    text(frame, row(body, summary_y), done.report.summary(), EMPHASIS);
    let path_label_y = summary_y + 1 + u16::from(roomy);
    if roomy {
        text(frame, row(body, path_label_y), "保存位置", EMPHASIS);
        text(
            frame,
            row(body, body.height - 1),
            "Tab 切换   Enter 确定   Esc 退出",
            PLAIN,
        );
    }
    let path_y = path_label_y + u16::from(roomy);
    let buttons_y = body.height - 1 - u16::from(roomy);
    let notice_rows = u16::from(done.notice.is_some());
    let path_rows = (buttons_y - path_y - notice_rows).min(3);
    message(
        frame,
        rows(body, path_y, path_rows),
        &done.report.path.to_string_lossy(),
        NORMAL,
    );
    if let Some(notice) = &done.notice {
        message(
            frame,
            row(body, buttons_y - 1),
            &format!("! {notice}"),
            EMPHASIS,
        );
    }
    buttons(
        frame,
        row(body, buttons_y),
        &DONE_ACTIONS,
        Some(done.focus),
        &mut hits,
    );
    hits
}

fn meter(frame: &mut Frame, body: Rect, y: u16, ratio: f64, elapsed: Duration) {
    let percent = (ratio * 100.0).floor() as u8;
    let seconds = elapsed.as_secs_f32();
    let label = if body.width >= 36 {
        format!("总进度 {percent:>3}%（按任务） / 已用时 {seconds:.1} 秒")
    } else {
        format!("{percent}% / {seconds:.1}s")
    };
    text(frame, row(body, y), label, PLAIN);
    let track = row(body, y + 1);
    let filled = (f64::from(track.width - 2) * ratio).floor() as u16;
    let buf = frame.buffer_mut();
    buf[(track.x, track.y)].set_symbol("[");
    for (idx, x) in (track.x + 1..track.right() - 1).enumerate() {
        let cell = &mut buf[(x, track.y)];
        if idx < usize::from(filled) {
            cell.set_symbol("=").set_style(INVERSE);
        } else {
            cell.set_symbol("-");
        }
    }
    buf[(track.right() - 1, track.y)].set_symbol("]");
}

fn buttons(
    frame: &mut Frame,
    area: Rect,
    actions: &[Action],
    focus: Option<usize>,
    hits: &mut Hits,
) {
    let wide = area.width >= 38 || actions.len() == 1;
    let preferred = if wide { 14 } else { 6 };
    let gap = u16::from(area.width >= 23);
    let count = actions.len() as u16;
    let width = preferred.min((area.width - (count - 1) * gap) / count);
    for (idx, &action) in actions.iter().enumerate() {
        let selected = focus == Some(idx);
        let label = match (action, wide) {
            (Action::Start, _) if selected => "> 开始生成",
            (Action::Start, _) => "开始生成",
            (Action::Open, true) => "打开报告",
            (Action::Open, false) => "打开",
            (Action::Again, true) if actions == FAILED_ACTIONS => "返回修改",
            (Action::Again, true) => "再次分析",
            (Action::Again, false) => "返回",
            (Action::Exit, _) => "退出",
        };
        let bounds = Rect::new(area.x + idx as u16 * (width + gap), area.y, width, 1);
        let style = if selected || action == Action::Start {
            BADGE
        } else {
            NORMAL
        };
        let label = if selected || action == Action::Start || width < 6 {
            label.to_owned()
        } else {
            format!("[{label}]")
        };
        frame.render_widget(Paragraph::new(label).centered().style(style), bounds);
        hits.buttons.push((bounds, action));
    }
}

fn row(area: Rect, y: u16) -> Rect {
    rows(area, y, 1)
}

fn rows(area: Rect, y: u16, height: u16) -> Rect {
    Rect::new(
        area.x,
        area.y + y,
        area.width,
        height.min(area.height.saturating_sub(y)),
    )
}

fn text<'a>(frame: &mut Frame, area: Rect, line: impl Into<Line<'a>>, style: Style) {
    frame.render_widget(Paragraph::new(line.into()).style(style), area);
}

fn message(frame: &mut Frame, area: Rect, message: &str, style: Style) {
    let safe: String = message
        .chars()
        .map(|c| if c.is_control() { ' ' } else { c })
        .collect();
    frame.render_widget(
        Paragraph::new(safe).style(style).wrap(Wrap { trim: false }),
        area,
    );
}

// A glyph keeps its identity as it falls, including across terminal resizes.
fn stream_code(x: i32, y: i32) -> u32 {
    let mut v = (x as u32).wrapping_mul(0x9e37_79b9) ^ (y as u32).wrapping_mul(0x85eb_ca6b);
    v = (v ^ (v >> 16)).wrapping_mul(0x7feb_352d);
    v = (v ^ (v >> 15)).wrapping_mul(0x846c_a68b);
    v ^ (v >> 16)
}

fn draw_streams(buf: &mut Buffer, area: Rect, panel: Rect, elapsed: Duration) {
    buf.set_style(area, NORMAL);
    // Keep one clear cell around the UI, including while the panel resizes.
    let left = panel.x.saturating_sub(1);
    let top = panel.y.saturating_sub(1);
    let breathing_room = Rect::new(
        left,
        top,
        panel.right().saturating_add(1) - left,
        panel.bottom().saturating_add(1) - top,
    );

    // Quantised luminance limits terminal colour changes. Only the background
    // uses intermediate greys; inputs, borders and buttons stay black/white.
    const GREYS: [u8; 11] = [0, 27, 41, 60, 82, 106, 137, 168, 201, 230, 255];
    let t = elapsed.as_secs_f64();
    for x in 0..i32::from(area.width) {
        let seed = stream_code(x, 91);
        let speed = 4.0 + f64::from(seed & 255) / 36.0;
        let offset = (t * speed) as i32 + (seed >> 24) as i32;
        let period = 22 + ((seed >> 8) % 15) as i32;
        for y in 0..area.height {
            let pos = Position::new(area.x + x as u16, area.y + y);
            if breathing_room.contains(pos) {
                continue;
            }
            let distance = offset - i32::from(y);
            let age = distance.rem_euclid(period);
            let trail = stream_code(x, distance.div_euclid(period));
            let length = period / 2 + (trail % 7) as i32;
            if age >= length {
                continue;
            }
            // One bright leading character with a progressively dimmer tail.
            let peak = 7 + ((trail >> 8) % 4) as i32;
            let level = if age == 0 {
                peak
            } else {
                1 + (peak - 2) * (length - age) / length
            };
            let code = stream_code(x, distance);
            // All 94 printable non-space ASCII glyphs, with extra weight on digits.
            let glyph = match code % 114 {
                n @ 0..94 => b'!' + n as u8,
                n => b'0' + (n % 10) as u8,
            };
            let v = GREYS[level as usize];
            buf[(pos.x, pos.y)]
                .set_char(glyph as char)
                .set_fg(Color::Rgb(v, v, v));
        }
    }
}
