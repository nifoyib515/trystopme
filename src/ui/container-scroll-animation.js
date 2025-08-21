import React, { useEffect, useRef } from "react";
import "./container-scroll-animation.css";

export function ContainerScroll({ titleComponent, children }) {
  const mediaRef = useRef(null);
  const titleRef = useRef(null);
  const containerRef = useRef(null);
  const metricsRef = useRef({ top: 0, height: 0, viewportH: 0 });
  const lastScrollYRef = useRef(0);
  const tickingRef = useRef(false);
  const activeRef = useRef(true);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Disable scroll animation entirely: fix positions and skip listeners
    if (true) {
      if (mediaRef.current) {
        mediaRef.current.style.transform = "none";
        mediaRef.current.style.opacity = "1";
      }
      if (titleRef.current) {
        titleRef.current.style.transform = "none";
        titleRef.current.style.opacity = "1";
      }
      return;
    }

    const recomputeMetrics = () => {
      const rect = container.getBoundingClientRect();
      const scrollY = window.scrollY || window.pageYOffset;
      metricsRef.current = {
        top: rect.top + scrollY,
        height: container.offsetHeight,
        viewportH: window.innerHeight || document.documentElement.clientHeight,
      };
    };

    const update = () => {
      tickingRef.current = false;
      if (!activeRef.current) return;
      const { top, height, viewportH } = metricsRef.current;
      const scrollY = lastScrollYRef.current;

      // quick in-viewport test
      if (scrollY > top + height || scrollY + viewportH < top) return;

      const total = height - viewportH;
      const rel = (scrollY + viewportH - top - viewportH);
      const progress = total > 0 ? Math.min(Math.max(rel / total, 0), 1) : 0;

      // Extremely subtle motion to avoid jank on mobile
      const translateY = -8 + 16 * progress; // -8px -> +8px
      const scale = 1 + progress * 0.01; // 1 -> 1.01
      if (mediaRef.current) {
        mediaRef.current.style.transform = `translateY(${translateY}px) scale(${scale}) translateZ(0)`;
        mediaRef.current.style.opacity = String(0.96 + progress * 0.04);
      }

      if (titleRef.current) {
        const titleTranslateY = 10 - progress * 20;
        const titleOpacity = 0.82 + progress * 0.18;
        titleRef.current.style.transform = `translateY(${titleTranslateY}px) translateZ(0)`;
        titleRef.current.style.opacity = String(titleOpacity);
      }
    };

    const onScroll = () => {
      lastScrollYRef.current = window.scrollY || window.pageYOffset;
      if (!tickingRef.current) {
        tickingRef.current = true;
        requestAnimationFrame(update);
      }
    };

    const onResize = () => {
      recomputeMetrics();
      onScroll();
    };

    recomputeMetrics();
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onResize);

    // Pause updates when far from viewport to save work
    const io = new IntersectionObserver((entries) => {
      const entry = entries[0];
      activeRef.current = entry.isIntersecting;
      if (entry.isIntersecting) {
        onResize();
      }
    }, { root: null, rootMargin: '200px 0px', threshold: 0 });
    io.observe(container);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onResize);
      io.disconnect();
    };
  }, []);

  return (
    <div ref={containerRef} className="container-scroll">
      <div className="container-scroll__sticky">
        <div ref={titleRef} className="container-scroll__title">
          {titleComponent}
        </div>
        <div className="container-scroll__media-wrapper">
          <div ref={mediaRef} className="container-scroll__media">
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}


