export type GroupId = 'body' | 'doors' | 'glass' | 'interior' | 'engine' | 'mechanical' | 'wheels' | 'chassis' | 'trim';
export type Vector = [number, number, number];

export interface Piece {
  /** English snake_case name: also the node name in the GLB. */
  id: string;
  group: GroupId;
  /** Name in Portuguese. */
  label: string;
  /** Name in English. */
  labelEn: string;
  /** One sentence about the real part, in Portuguese and in English. */
  info?: string;
  infoEn?: string;
  faces: number;
  min: Vector;
  max: Vector;
  center: Vector;
  /** Rotation pivot in model space (glTF axes: +Y up, +Z front, +X car left). The node origin sits on it. */
  pivot?: Vector;
  /** Rotation axis for moving parts (unit vector), or null. */
  axis?: Vector | null;
  /** Id of the piece this one moves with (door assembly, wheel assembly, steering knuckle). */
  rig?: string;
}

export interface Manifest {
  name: string;
  author: string;
  source: string;
  sourceYear: number;
  license: string;
  licenseUrl: string;
  changes: string;
  scope: string;
  triangles?: number;
  objects: Piece[];
}

export const groups: { id: GroupId; name: string; subtitle: string; description: string; working: string }[] = [
  { id: 'body', name: 'Carroceria', subtitle: 'A silhueta que atravessa gerações',
    description: 'Monobloco, capô, tampa do motor, os quatro para-lamas e os estribos. As curvas vieram de uma foto oficial de 1965 e foram refeitas em superfícies lisas, pra pintura brilhar sem ondulação.',
    working: 'A carroceria é aparafusada à plataforma. O capô dianteiro abre o porta-malas; a tampa traseira, o motor. Cada para-lama é aparafusado e sai inteiro, com um friso de borracha na junta.' },
  { id: 'doors', name: 'Portas', subtitle: 'Entra que sempre cabe mais uma história',
    description: 'As duas portas com frisos, canaletas, maçanetas e o retrovisor do motorista. Abra a porta pelo comando e veja o conjunto inteiro girar junto.',
    working: 'Cada porta tem 950 mm e gira em duas dobradiças na coluna dianteira, abrindo cerca de 80°. O vidro desce por uma canaleta de borracha e feltro; o quebra-vento gira no próprio eixo.' },
  { id: 'glass', name: 'Vidros', subtitle: 'O mundo visto de dentro do besouro',
    description: 'Para-brisa, vidro traseiro, vidros laterais, quebra-ventos e as borrachas que seguram cada um no lugar.',
    working: 'O para-brisa e o vidro traseiro ficam presos só pela borracha de perfil, sem cola. Nas portas, o vidro desce com a manivela e o quebra-vento joga ar pra dentro da cabine.' },
  { id: 'interior', name: 'Interior e painel', subtitle: 'Só o necessário. E muita memória.',
    description: 'Bancos de encosto baixo, painel de chapa pintada, velocímetro, volante de dois raios, alavancas e pedais. Isole o conjunto pra ver tudo de pertinho.',
    working: 'O volante comanda a caixa de direção lá na frente. A alavanca no túnel escolhe as quatro marchas, o freio de mão fica entre os bancos e o painel reúne velocímetro e marcador de combustível.' },
  { id: 'engine', name: 'Motor boxer', subtitle: 'O coração fica lá atrás',
    description: 'O quatro cilindros opostos de 1.192 cm³ e 34 cv, refrigerado a ar, com carburador, dínamo, ventoinha e o escapamento de duas ponteiras. Cada peça foi modelada por código, pelas medidas, uma a uma.',
    working: 'Os pistões trabalham em pares opostos. A correia gira o dínamo e a ventoinha, que sopra ar pelas aletas dos cilindros: 1,8 volta de ventoinha pra cada volta do virabrequim.' },
  { id: 'mechanical', name: 'Câmbio, suspensão e freios', subtitle: 'Entre a rua e o caminho',
    description: 'Eixo dianteiro de barras de torção, caixa de direção, câmbio de quatro marchas, semieixos oscilantes, amortecedores e os quatro tambores de freio.',
    working: 'Na frente, dois tubos guardam as barras de torção e os braços arrastados seguram as mangas de eixo. Atrás, o câmbio leva o movimento às rodas pelos semieixos. Use “Manobra” pra ver a direção trabalhar.' },
  { id: 'wheels', name: 'Rodas e pneus', subtitle: 'Cromado, borracha e asfalto',
    description: 'Quatro rodas de aço 4J × 15 de cinco parafusos, pneus diagonais 5.60-15 de faixa branca e calotas cromadas.',
    working: 'Em “Manobra”, as rodas dianteiras esterçam até 34° por dentro e 28° por fora, e todas rolam sem escorregar. A roda é parafusada direto no tambor de freio; a calota entra por pressão.' },
  { id: 'chassis', name: 'Plataforma', subtitle: 'A base de tudo',
    description: 'A espinha central com o túnel, as duas metades do assoalho, o tanque de combustível e a bateria.',
    working: 'A plataforma recebe o eixo dianteiro na cabeça do chassi e o câmbio no garfo traseiro. A carroceria é aparafusada por cima, em toda a borda do assoalho.' },
  { id: 'trim', name: 'Faróis e acabamentos', subtitle: 'O charme mora nos detalhes',
    description: 'Faróis, piscas, lanternas, para-choques, frisos de alumínio, maçanetas, limpadores, retrovisor e as placas.',
    working: 'Faróis iluminam o caminho; lanternas e piscas avisam quem vem atrás. Ligue os comandos pra ver luzes e limpadores funcionando.' },
];

export function assertManifest(value: unknown): asserts value is Manifest {
  if (!value || typeof value !== 'object' || !('objects' in value) || !Array.isArray(value.objects) || value.objects.length === 0 || value.objects.length > 2000) {
    throw new Error('O catálogo de peças não pôde ser lido.');
  }
  const ids = new Set<string>();
  for (const p of value.objects as Piece[]) {
    if (!p || typeof p.id !== 'string' || ids.has(p.id) || typeof p.label !== 'string' || typeof p.labelEn !== 'string' || !groups.some(g => g.id === p.group)
      || ![p.min, p.max, p.center].every(v => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite))
      || p.min.some((v, i) => v > p.max[i])) {
      throw new Error('Há uma peça inválida no catálogo.');
    }
    ids.add(p.id);
  }
}
