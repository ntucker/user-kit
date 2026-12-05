// Android hands us shared text; Chrome sends PGN as text/plain, other apps as application/x-chess-pgn.
const ACCEPTED = ['application/x-chess-pgn', 'text/plain'];
export function accepts(mime: string): boolean {
  return ACCEPTED.includes(mime);
}
