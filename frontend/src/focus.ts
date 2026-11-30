import { useEffect } from "react";

export function useDialogFocus() {
  useEffect(() => {
    const dialogs = document.querySelectorAll<HTMLElement>(
      '[role="dialog"]'
    );

    const dialog = dialogs[dialogs.length - 1];

    if (!dialog) return;

    const previous = document.activeElement as HTMLElement | null;

    function focusable() {
      return Array.from(
        dialog.querySelectorAll<HTMLElement>(
          'button:not([disabled]), input:not([disabled]), ' +
          'textarea:not([disabled]), select:not([disabled]), ' +
          'a[href], [tabindex="0"]'
        )
      ).filter(element => element.getClientRects().length > 0);
    }

    if (!dialog.contains(document.activeElement)) {
      focusable()[0]?.focus();
    }

    function trap(event: KeyboardEvent) {
      if (event.key !== "Tab") return;

      const items = focusable();

      if (!items.length) {
        event.preventDefault();
        return;
      }

      const first = items[0];
      const last = items[items.length - 1];

      if (event.shiftKey && (
        document.activeElement === first ||
        !dialog.contains(document.activeElement)
      )) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (
        document.activeElement === last ||
        !dialog.contains(document.activeElement)
      )) {
        event.preventDefault();
        first.focus();
      }
    }

    dialog.addEventListener("keydown", trap);

    return () => {
      dialog.removeEventListener("keydown", trap);

      if (previous?.isConnected) {
        previous.focus();
      }
    };
  }, []);
}
