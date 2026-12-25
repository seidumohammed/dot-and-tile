type Props = {
  name: string;
  alt: string;
  /** How wide the picture is on the page, so the browser can pick the smallest file. */
  sizes: string;
  /** Set on the main picture of a page, which should load before anything else. */
  first?: boolean;
};

const WIDTHS = [400, 800, 1200];

export function Picture({ name, alt, sizes, first = false }: Props) {
  const file = (width: number) => `/pictures/${name}-${width}.webp`;
  return (
    <img
      src={file(800)}
      srcSet={WIDTHS.map((width) => `${file(width)} ${width}w`).join(", ")}
      sizes={sizes}
      alt={alt}
      width={800}
      height={800}
      loading={first ? "eager" : "lazy"}
      fetchPriority={first ? "high" : "auto"}
      decoding={first ? "sync" : "async"}
    />
  );
}
