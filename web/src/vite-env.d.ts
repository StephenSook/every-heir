declare module 'virtual:readme-facts' {
  type ReadmeFacts = ReturnType<typeof import('../plugins/readme-facts.ts').extractReadmeFacts>;
  export const holdingsCommand: ReadmeFacts['holdingsCommand'];
  export const questions: ReadmeFacts['questions'];
}
