import Image from 'next/image';

export function WormholeMark() {
  return (
    <a className="world-brand-link" href="http://127.0.0.1:47653/" target="_blank"
      rel="noopener noreferrer" aria-label="Ouvrir Wormhole" title="Ouvrir Wormhole">
      <Image src="/logo_k.svg" width={209} height={92} alt="" />
    </a>
  );
}
