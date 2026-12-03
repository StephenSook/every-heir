const tractParameter = /(\s--param\s+tract=)[\w.-]+(?=\s|$)/;
const dateParameter = /(\s--param\s+'as_of=")[^"]+(?="')/;

export function createHoldingsCommandFormatter(command: string) {
  if (!tractParameter.test(command) || !dateParameter.test(command)) {
    throw new Error('The holdings command in README.md must have tract and as_of parameters.');
  }

  return (tract: string, asof: string) => command
    .replace(tractParameter, (_, prefix: string) => `${prefix}${tract}`)
    .replace(dateParameter, (_, prefix: string) => `${prefix}${asof}`);
}
