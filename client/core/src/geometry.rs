// client/core/src/geometry.rs
//! Window placement near the mouse cursor, clamped to a monitor work area. Physical pixels.

/// Distance between the cursor and the window corner.
pub const CURSOR_OFFSET: i32 = 12;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub width: i32,
    pub height: i32,
}

/// Top-left position for a window of `size` (w, h): below-right of the cursor, flipped to the
/// other side when it would not fit, then clamped into `work`. A window larger than the work
/// area is aligned to its top-left corner.
pub fn place_near_cursor(cursor: (i32, i32), size: (i32, i32), work: Rect) -> (i32, i32) {
    let (w, h) = size;
    let mut x = cursor.0 + CURSOR_OFFSET;
    let mut y = cursor.1 + CURSOR_OFFSET;
    if x + w > work.x + work.width {
        x = cursor.0 - CURSOR_OFFSET - w;
    }
    if y + h > work.y + work.height {
        y = cursor.1 - CURSOR_OFFSET - h;
    }
    (clamp_axis(x, w, work.x, work.width), clamp_axis(y, h, work.y, work.height))
}

fn clamp_axis(pos: i32, len: i32, start: i32, avail: i32) -> i32 {
    let max = start + avail - len;
    if max < start {
        return start;
    }
    pos.clamp(start, max)
}

#[cfg(test)]
mod tests {
    use super::*;

    const WORK: Rect = Rect { x: 0, y: 0, width: 1920, height: 1040 };

    #[test]
    fn mid_screen_is_offset_from_cursor() {
        assert_eq!(place_near_cursor((500, 300), (420, 640), WORK), (512, 312));
    }

    #[test]
    fn flips_left_and_up_near_bottom_right() {
        assert_eq!(place_near_cursor((1900, 1000), (420, 640), WORK), (1468, 348));
    }

    #[test]
    fn clamps_into_work_area() {
        // Flipped position would go above/left of the work area.
        let small = Rect { x: 100, y: 50, width: 500, height: 700 };
        assert_eq!(place_near_cursor((110, 60), (480, 690), small), (100, 50));
    }

    #[test]
    fn second_monitor_with_negative_origin() {
        let left = Rect { x: -1920, y: 0, width: 1920, height: 1040 };
        assert_eq!(place_near_cursor((-10, 20), (420, 640), left), (-442, 32));
    }

    #[test]
    fn oversized_window_aligns_to_origin() {
        let tiny = Rect { x: 10, y: 20, width: 300, height: 300 };
        assert_eq!(place_near_cursor((50, 50), (420, 640), tiny), (10, 20));
    }
}
