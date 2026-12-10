// Reference solution. Not shipped to participants; used to validate the task.
use std::cell::UnsafeCell;
use std::mem::MaybeUninit;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Arc;

struct Ring<T> {
    slots: Box<[UnsafeCell<MaybeUninit<T>>]>,
    head: AtomicUsize, // next index to read
    tail: AtomicUsize, // next index to write
}

// Safety: indices are only advanced by their owning half, and the Arc is only
// ever shared between exactly one Producer and one Consumer.
unsafe impl<T: Send> Send for Ring<T> {}
unsafe impl<T: Send> Sync for Ring<T> {}

impl<T> Ring<T> {
    fn capacity(&self) -> usize {
        self.slots.len() - 1
    }

    fn next(&self, index: usize) -> usize {
        let n = index + 1;
        if n == self.slots.len() {
            0
        } else {
            n
        }
    }
}

impl<T> Drop for Ring<T> {
    fn drop(&mut self) {
        let mut head = self.head.load(Ordering::Relaxed);
        let tail = self.tail.load(Ordering::Relaxed);
        while head != tail {
            // Safety: slots in [head, tail) are initialised and not yet taken.
            unsafe { (*self.slots[head].get()).assume_init_drop() };
            head = self.next(head);
        }
    }
}

pub struct Producer<T> {
    ring: Arc<Ring<T>>,
}

pub struct Consumer<T> {
    ring: Arc<Ring<T>>,
}

pub fn channel<T>(capacity: usize) -> (Producer<T>, Consumer<T>) {
    assert!(capacity > 0, "capacity must be non-zero");
    // One spare slot keeps full distinguishable from empty.
    let mut slots = Vec::with_capacity(capacity + 1);
    slots.resize_with(capacity + 1, || UnsafeCell::new(MaybeUninit::uninit()));
    let ring = Arc::new(Ring {
        slots: slots.into_boxed_slice(),
        head: AtomicUsize::new(0),
        tail: AtomicUsize::new(0),
    });
    (
        Producer { ring: Arc::clone(&ring) },
        Consumer { ring },
    )
}

impl<T> Producer<T> {
    pub fn push(&mut self, value: T) -> Result<(), T> {
        let ring = &*self.ring;
        let tail = ring.tail.load(Ordering::Relaxed);
        let next = ring.next(tail);
        if next == ring.head.load(Ordering::Acquire) {
            return Err(value);
        }
        // Safety: this slot is outside [head, tail) so the consumer never reads it.
        unsafe { (*ring.slots[tail].get()).write(value) };
        ring.tail.store(next, Ordering::Release);
        Ok(())
    }
}

impl<T> Consumer<T> {
    pub fn pop(&mut self) -> Option<T> {
        let ring = &*self.ring;
        let head = ring.head.load(Ordering::Relaxed);
        if head == ring.tail.load(Ordering::Acquire) {
            return None;
        }
        // Safety: slot is initialised and the producer will not overwrite it
        // until head advances below.
        let value = unsafe { (*ring.slots[head].get()).assume_init_read() };
        ring.head.store(ring.next(head), Ordering::Release);
        Some(value)
    }
}

impl<T> Producer<T> {
    pub fn capacity(&self) -> usize {
        self.ring.capacity()
    }
}
