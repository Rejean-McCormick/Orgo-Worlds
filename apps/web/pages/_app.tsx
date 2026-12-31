import type { AppProps } from 'next/app';
import Head from 'next/head';
import '../public/facet-tokens.css';
import '../src/styles.css';

export default function App({ Component, pageProps }: AppProps) {
  return (
    <>
      <Head><link rel="icon" href="/logo_k.svg" type="image/svg+xml" /></Head>
      <Component {...pageProps} />
    </>
  );
}
