import { useEffect } from "react";

export function MotionEngine() {
  useEffect(() => {
    const root = document.documentElement;

    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    );

    let frame = 0;
    let x = -1000;
    let y = -1000;

    let current: HTMLElement | null = null;

    const animatedSelector = [
      ".panel",
      ".metric",
      ".repo-card",
      ".system-topology",
      ".pipeline-node",
      ".finding",
      ".gate",
      ".execution-path",
      ".workspace-hero",
      ".page-heading",
      ".table-wrap",
      ".landing-feature",
      ".assurance-layer",
      ".demo-stage"
    ].join(",");

    function update() {
      root.style.setProperty("--motion-x", `${x}px`);
      root.style.setProperty("--motion-y", `${y}px`);

      if (current && current.isConnected) {
        const rect = current.getBoundingClientRect();

        current.style.setProperty(
          "--local-x", `${x - rect.left}px`
        );

        current.style.setProperty(
          "--local-y", `${y - rect.top}px`
        );
      }
    }

    function pointer(event: PointerEvent) {
      if (reduced.matches) return;

      x = event.clientX;
      y = event.clientY;

      const next = event.target instanceof Element
        ? event.target.closest<HTMLElement>(
            animatedSelector
          )
        : null;

      if (current !== next) {
        current?.classList.remove("motion-hover");
        current = next;
        current?.classList.add("motion-hover");
      }

      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(update);
    }

    function leave() {
      current?.classList.remove("motion-hover");
      current = null;

      root.style.setProperty("--motion-x", "-1000px");
      root.style.setProperty("--motion-y", "-1000px");
    }

    const visited = new WeakSet<Element>();

    const intersection = new IntersectionObserver(
      entries => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;

          if (!reduced.matches) {
            entry.target.classList.add("motion-visible");
          }

          intersection.unobserve(entry.target);
        }
      },
      { threshold: 0.04 }
    );

    function scan() {
      document.querySelectorAll(animatedSelector)
        .forEach((element, index) => {
          if (visited.has(element)) return;

          visited.add(element);

          if (element instanceof HTMLElement) {
            element.style.setProperty(
              "--motion-delay",
              `${Math.min(index % 6, 5) * 35}ms`
            );
          }

          intersection.observe(element);
        });
    }

    let scanFrame = 0;

    const observer = new MutationObserver(records => {
      if (!records.some(r =>
        r.addedNodes.length || r.removedNodes.length
      )) return;

      cancelAnimationFrame(scanFrame);
      scanFrame = requestAnimationFrame(scan);
    });

    observer.observe(document.body, {
      childList: true,
      subtree: true
    });

    function scroll() {
      if (reduced.matches) return;

      root.style.setProperty(
        "--motion-scroll",
        `${Math.min(window.scrollY, 1000)}px`
      );
    }

    window.addEventListener(
      "pointermove", pointer, { passive: true }
    );

    window.addEventListener("blur", leave);

    document.documentElement.addEventListener(
      "pointerleave", leave
    );

    window.addEventListener(
      "scroll", scroll, { passive: true }
    );

    scan();
    scroll();

    return () => {
      observer.disconnect();
      intersection.disconnect();

      cancelAnimationFrame(frame);
      cancelAnimationFrame(scanFrame);

      window.removeEventListener("pointermove", pointer);
      window.removeEventListener("blur", leave);
      window.removeEventListener("scroll", scroll);

      document.documentElement.removeEventListener(
        "pointerleave", leave
      );

      leave();
    };
  }, []);

  return null;
}
