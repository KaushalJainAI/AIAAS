// @vitest-environment jsdom
/**
 * Escape closes only the top-most modal, and a modal holds focus while it is
 * open: it moves in on open, Tab cycles inside it, and focus goes back to the
 * opener when it closes. Before this, every open Modal listened on window, so
 * Escape on a confirm also closed the form under it and lost its edits.
 */
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { Modal, ModalBody } from '../Modal';

function Outer({ showInner, onOuterClose, onInnerClose }: {
  showInner: boolean;
  onOuterClose: () => void;
  onInnerClose: () => void;
}) {
  return (
    <Modal label="Form" onClose={onOuterClose}>
      <ModalBody>
        <button type="button">Name</button>
        <button type="button">Save</button>
        {showInner && (
          <Modal label="Confirm" onClose={onInnerClose}>
            <ModalBody>
              <button type="button">Cancel</button>
              <button type="button">Delete</button>
            </ModalBody>
          </Modal>
        )}
      </ModalBody>
    </Modal>
  );
}

describe('Modal Escape', () => {
  it('closes only the top-most modal', () => {
    const onOuterClose = vi.fn();
    const onInnerClose = vi.fn();
    // The confirm opens after the form, as it does in the app.
    const { rerender } = render(
      <Outer showInner={false} onOuterClose={onOuterClose} onInnerClose={onInnerClose} />,
    );
    rerender(<Outer showInner onOuterClose={onOuterClose} onInnerClose={onInnerClose} />);

    fireEvent.keyDown(document, { key: 'Escape' });

    expect(onInnerClose).toHaveBeenCalledTimes(1);
    expect(onOuterClose).not.toHaveBeenCalled();
  });

  it('reaches the next modal down once the top one has closed', () => {
    const onOuterClose = vi.fn();
    const onInnerClose = vi.fn();
    const { rerender } = render(
      <Outer showInner onOuterClose={onOuterClose} onInnerClose={onInnerClose} />,
    );

    rerender(<Outer showInner={false} onOuterClose={onOuterClose} onInnerClose={onInnerClose} />);
    fireEvent.keyDown(document, { key: 'Escape' });

    expect(onOuterClose).toHaveBeenCalledTimes(1);
    expect(onInnerClose).not.toHaveBeenCalled();
  });

  it('keeps the stack order when the parent re-renders with a new onClose', () => {
    const onOuterClose = vi.fn();
    const onInnerClose = vi.fn();
    const { rerender } = render(
      <Outer showInner={false} onOuterClose={onOuterClose} onInnerClose={onInnerClose} />,
    );
    rerender(<Outer showInner onOuterClose={onOuterClose} onInnerClose={onInnerClose} />);

    // A new callback identity on every render, as inline handlers produce.
    rerender(<Outer showInner onOuterClose={() => onOuterClose()} onInnerClose={() => onInnerClose()} />);
    fireEvent.keyDown(document, { key: 'Escape' });

    expect(onInnerClose).toHaveBeenCalledTimes(1);
    expect(onOuterClose).not.toHaveBeenCalled();
  });
});

describe('Modal focus', () => {
  it('moves focus to the first control on open', () => {
    render(
      <Modal label="Form" onClose={() => {}}>
        <ModalBody>
          <button type="button">First</button>
          <button type="button">Second</button>
        </ModalBody>
      </Modal>,
    );
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'First' }));
  });

  it('wraps Tab from the last control to the first, and Shift+Tab back', () => {
    render(
      <Modal label="Form" onClose={() => {}}>
        <ModalBody>
          <button type="button">First</button>
          <button type="button">Last</button>
        </ModalBody>
      </Modal>,
    );
    const first = screen.getByRole('button', { name: 'First' });
    const last = screen.getByRole('button', { name: 'Last' });

    last.focus();
    fireEvent.keyDown(last, { key: 'Tab' });
    expect(document.activeElement).toBe(first);

    fireEvent.keyDown(first, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(last);
  });

  it('brings focus back inside when it has left the dialog', () => {
    render(
      <Modal label="Form" onClose={() => {}}>
        <ModalBody>
          <button type="button">First</button>
        </ModalBody>
      </Modal>,
    );
    const outside = document.createElement('button');
    document.body.appendChild(outside);
    outside.focus();

    fireEvent.keyDown(outside, { key: 'Tab' });

    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'First' }));
    outside.remove();
  });

  it('returns focus to the opener when it closes', () => {
    const opener = document.createElement('button');
    opener.textContent = 'Open';
    document.body.appendChild(opener);
    opener.focus();

    const { rerender } = render(<Host open />);
    expect(document.activeElement).not.toBe(opener);

    rerender(<Host open={false} />);
    expect(document.activeElement).toBe(opener);
    opener.remove();
  });
});

function Host({ open }: { open: boolean }) {
  return (
    <>
      {open && (
        <Modal label="Form" onClose={() => {}}>
          <ModalBody>
            <button type="button">Inside</button>
          </ModalBody>
        </Modal>
      )}
    </>
  );
}
