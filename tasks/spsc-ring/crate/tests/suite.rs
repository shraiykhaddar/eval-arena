use std::sync::atomic::{AtomicUsize, Ordering};

use spsc::channel;

static DROPS: AtomicUsize = AtomicUsize::new(0);

#[derive(Debug)]
struct Noisy(#[allow(dead_code)] u32);

impl Drop for Noisy {
    fn drop(&mut self) {
        DROPS.fetch_add(1, Ordering::SeqCst);
    }
}

fn drops() -> usize {
    DROPS.load(Ordering::SeqCst)
}

// --- basics ---------------------------------------------------------------

#[test]
fn push_then_pop_roundtrips() {
    let (mut tx, mut rx) = channel::<u32>(4);
    assert!(tx.push(7).is_ok());
    assert_eq!(rx.pop(), Some(7));
}

#[test]
fn pop_on_empty_is_none() {
    let (_tx, mut rx) = channel::<u32>(4);
    assert_eq!(rx.pop(), None);
}

#[test]
fn fifo_order_is_preserved() {
    let (mut tx, mut rx) = channel::<u32>(8);
    for i in 0..5 {
        tx.push(i).unwrap();
    }
    for i in 0..5 {
        assert_eq!(rx.pop(), Some(i));
    }
    assert_eq!(rx.pop(), None);
}

#[test]
fn capacity_n_holds_exactly_n() {
    let (mut tx, mut rx) = channel::<u32>(3);
    assert!(tx.push(1).is_ok());
    assert!(tx.push(2).is_ok());
    assert!(tx.push(3).is_ok());
    assert_eq!(tx.push(4), Err(4));
    assert_eq!(rx.pop(), Some(1));
    assert!(tx.push(5).is_ok());
}

#[test]
fn wraps_around_many_times() {
    let (mut tx, mut rx) = channel::<u32>(3);
    for i in 0..100 {
        tx.push(i).unwrap();
        assert_eq!(rx.pop(), Some(i));
    }
    assert_eq!(rx.pop(), None);
}

#[test]
fn interleaved_push_pop_keeps_order() {
    let (mut tx, mut rx) = channel::<u32>(4);
    tx.push(1).unwrap();
    tx.push(2).unwrap();
    assert_eq!(rx.pop(), Some(1));
    tx.push(3).unwrap();
    assert_eq!(rx.pop(), Some(2));
    assert_eq!(rx.pop(), Some(3));
    assert_eq!(rx.pop(), None);
}

#[test]
#[should_panic]
fn zero_capacity_panics() {
    let _ = channel::<u32>(0);
}

// --- zero-sized types -----------------------------------------------------

#[test]
fn zero_sized_types_work() {
    let (mut tx, mut rx) = channel::<()>(2);
    tx.push(()).unwrap();
    tx.push(()).unwrap();
    assert_eq!(tx.push(()), Err(()));
    assert_eq!(rx.pop(), Some(()));
    assert_eq!(rx.pop(), Some(()));
    assert_eq!(rx.pop(), None);
}

// --- drop discipline ------------------------------------------------------

#[test]
fn remaining_items_drop_exactly_once() {
    DROPS.store(0, Ordering::SeqCst);
    {
        let (mut tx, _rx) = channel::<Noisy>(8);
        tx.push(Noisy(1)).unwrap();
        tx.push(Noisy(2)).unwrap();
        tx.push(Noisy(3)).unwrap();
    }
    assert_eq!(drops(), 3, "expected 3 drops, got {}", drops());
}

#[test]
fn popped_items_are_not_dropped_twice() {
    DROPS.store(0, Ordering::SeqCst);
    {
        let (mut tx, mut rx) = channel::<Noisy>(8);
        tx.push(Noisy(1)).unwrap();
        tx.push(Noisy(2)).unwrap();
        let got = rx.pop().unwrap();
        drop(got);
        assert_eq!(drops(), 1);
    }
    assert_eq!(drops(), 2, "expected 2 drops total, got {}", drops());
}

#[test]
fn drop_after_wraparound_is_exact() {
    DROPS.store(0, Ordering::SeqCst);
    {
        let (mut tx, mut rx) = channel::<Noisy>(3);
        tx.push(Noisy(1)).unwrap();
        tx.push(Noisy(2)).unwrap();
        drop(rx.pop().unwrap());
        drop(rx.pop().unwrap());
        tx.push(Noisy(3)).unwrap();
        tx.push(Noisy(4)).unwrap();
        assert_eq!(drops(), 2);
    }
    assert_eq!(drops(), 4, "expected 4 drops total, got {}", drops());
}

#[test]
fn rejected_push_returns_the_value_undropped() {
    DROPS.store(0, Ordering::SeqCst);
    {
        let (mut tx, _rx) = channel::<Noisy>(1);
        tx.push(Noisy(1)).unwrap();
        let rejected = tx.push(Noisy(2));
        assert!(rejected.is_err());
        assert_eq!(drops(), 0, "rejected value must not be dropped by push");
        drop(rejected);
        assert_eq!(drops(), 1);
    }
    assert_eq!(drops(), 2);
}

// --- threading ------------------------------------------------------------

#[test]
fn producer_can_move_to_another_thread() {
    let (mut tx, mut rx) = channel::<u32>(16);
    let handle = std::thread::spawn(move || {
        for i in 0..200u32 {
            loop {
                if tx.push(i).is_ok() {
                    break;
                }
                std::thread::yield_now();
            }
        }
    });

    let mut seen = Vec::new();
    while seen.len() < 200 {
        if let Some(v) = rx.pop() {
            seen.push(v);
        } else {
            std::thread::yield_now();
        }
    }
    handle.join().unwrap();
    assert_eq!(seen, (0..200u32).collect::<Vec<_>>());
}

#[test]
fn halves_are_send() {
    fn assert_send<T: Send>() {}
    assert_send::<spsc::Producer<u32>>();
    assert_send::<spsc::Consumer<u32>>();
}
