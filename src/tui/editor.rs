use unicode_segmentation::{GraphemeCursor, UnicodeSegmentation};
use unicode_width::UnicodeWidthStr;

#[derive(Default)]
pub(super) struct Editor {
    text: String,
    cursor: usize,
    first: usize,
    width: u16,
}

pub(super) struct Visible<'a> {
    pub text: &'a str,
    pub cursor: u16,
    pub more_left: bool,
    pub more_right: bool,
}

impl Editor {
    pub fn text(&self) -> &str {
        &self.text
    }

    pub fn insert(&mut self, text: &str) -> bool {
        let text: String = text.chars().filter(|c| !c.is_control()).collect();
        if text.is_empty() {
            return false;
        }
        self.first = self.first.min(self.cursor);
        self.text.insert_str(self.cursor, &text);
        self.cursor += text.len();
        let mut boundary = GraphemeCursor::new(self.cursor, self.text.len(), true);
        if !boundary.is_boundary(&self.text, 0).unwrap() {
            self.cursor = boundary
                .next_boundary(&self.text, 0)
                .unwrap()
                .unwrap_or(self.text.len());
        }
        self.sync_start();
        true
    }

    pub fn left(&mut self) {
        self.cursor = self.text[..self.cursor]
            .grapheme_indices(true)
            .next_back()
            .map_or(0, |(idx, _)| idx);
    }

    pub fn right(&mut self) {
        if let Some(cluster) = self.text[self.cursor..].graphemes(true).next() {
            self.cursor += cluster.len();
        }
    }

    pub fn home(&mut self) {
        self.cursor = 0;
    }

    pub fn end(&mut self) {
        self.cursor = self.text.len();
    }

    pub fn delete(&mut self) -> bool {
        let from = self.cursor;
        self.right();
        self.remove(from, self.cursor)
    }

    pub fn backspace(&mut self) -> bool {
        let to = self.cursor;
        self.left();
        self.remove(self.cursor, to)
    }

    fn remove(&mut self, from: usize, to: usize) -> bool {
        if from == to {
            return false;
        }
        self.first = self.first.min(from);
        self.text.replace_range(from..to, "");
        self.cursor = self.boundary_at_or_before(from);
        self.sync_start();
        true
    }

    fn boundary_at_or_before(&self, index: usize) -> usize {
        let mut boundary = GraphemeCursor::new(index, self.text.len(), true);
        if boundary.is_boundary(&self.text, 0).unwrap() {
            index
        } else {
            boundary.prev_boundary(&self.text, 0).unwrap().unwrap_or(0)
        }
    }

    fn sync_start(&mut self) {
        self.first = self.boundary_at_or_before(self.first.min(self.cursor));
    }

    pub fn click(&mut self, column: u16, width: u16) {
        let column = usize::from(column.min(width.saturating_sub(1)));
        let mut x = 0;
        self.cursor = self.first;
        for cluster in self.text[self.first..].graphemes(true) {
            let cells = cluster.width();
            if x + cells > width as usize || column < x + cells.div_ceil(2) {
                break;
            }
            self.cursor += cluster.len();
            x += cells;
        }
    }

    pub fn visible(&mut self, width: u16) -> Visible<'_> {
        if width > self.width {
            self.first = 0;
        }
        self.width = width;
        let width = usize::from(width);
        self.first = self.first.min(self.cursor);

        // Work backwards from the caret, reserving one cell for it even at EOF.
        let mut columns = 0;
        for (idx, cluster) in self.text[self.first..self.cursor]
            .grapheme_indices(true)
            .rev()
        {
            let cells = cluster.width();
            if columns + cells >= width {
                self.first += idx + cluster.len();
                break;
            }
            columns += cells;
        }

        let mut end = self.cursor;
        let mut total = columns;
        for cluster in self.text[self.cursor..].graphemes(true) {
            total += cluster.width();
            if total > width {
                break;
            }
            end += cluster.len();
        }

        Visible {
            text: &self.text[self.first..end],
            cursor: columns as u16,
            more_left: self.first > 0,
            more_right: end < self.text.len(),
        }
    }
}
