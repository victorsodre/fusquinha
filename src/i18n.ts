import { groups, type GroupId, type Piece } from './catalog.ts';

export type Locale = 'en' | 'pt-BR';

const englishGroups: Record<GroupId, { name: string; subtitle: string; description: string; working: string }> = {
  body: { name: 'Bodywork', subtitle: 'A silhouette that spans generations', description: 'Body shell, front hood, engine lid, the four fenders, and the running boards. The curves came from an official 1965 photo and were rebuilt as smooth surfaces, so the paint shines without a ripple.', working: 'The body is bolted to the platform. The front hood opens the luggage compartment; the rear lid opens the engine bay. Each fender is bolted on and comes off whole, with a rubber welt in the joint.' },
  doors: { name: 'Doors', subtitle: 'There is always room for another story', description: 'Both doors with their moldings, window channels, handles, and the driver’s mirror. Open the door with its control and watch the whole assembly swing together.', working: 'Each door is 950 mm wide and swings on two hinges at the front pillar, opening about 80°. The glass slides down a rubber and felt channel; the vent window pivots on its own axis.' },
  glass: { name: 'Glass', subtitle: 'The world seen from inside the Beetle', description: 'Windshield, rear window, side windows, vent windows, and the rubber seals that hold each one in place.', working: 'The windshield and the rear window are held only by their profiled rubber seals, with no glue. In the doors, the glass winds down with the crank and the vent window scoops air into the cabin.' },
  interior: { name: 'Interior and dashboard', subtitle: 'Only what is needed, and plenty of memories', description: 'Low-back seats, painted steel dashboard, speedometer, two-spoke steering wheel, levers, and pedals. Isolate the group to see everything up close.', working: 'The steering wheel works the steering box up front. The lever on the tunnel picks the four gears, the handbrake sits between the seats, and the dashboard groups the speedometer and the fuel gauge.' },
  engine: { name: 'Boxer engine', subtitle: 'The heart lives in the back', description: 'The air-cooled 1,192 cc, 34 hp flat four, with its carburetor, generator, cooling fan, and the twin-tailpipe exhaust. Every part was modeled in code from its measurements, one by one.', working: 'The pistons work in opposing pairs. The belt turns the generator and the fan, which blows air through the cylinder fins: 1.8 fan turns for every crankshaft turn.' },
  mechanical: { name: 'Gearbox, suspension, and brakes', subtitle: 'Between the road and the journey', description: 'Torsion-bar front axle, steering box, four-speed gearbox, swing axles, shock absorbers, and the four brake drums.', working: 'Up front, two tubes house the torsion bars and the trailing arms carry the steering knuckles. At the rear, the gearbox drives the wheels through the swing axles. Use “Maneuver” to watch the steering at work.' },
  wheels: { name: 'Wheels and tires', subtitle: 'Chrome, rubber, and asphalt', description: 'Four 4J × 15 five-bolt steel wheels, 5.60-15 crossply whitewall tires, and chrome hubcaps.', working: 'In “Maneuver”, the front wheels steer up to 34° inside and 28° outside, and all four roll without slipping. The wheel bolts straight onto the brake drum; the hubcap snaps on.' },
  chassis: { name: 'Platform', subtitle: 'The foundation of everything', description: 'The central backbone with its tunnel, the two floor pan halves, the fuel tank, and the battery.', working: 'The platform takes the front axle at the frame head and the gearbox in the rear fork. The body is bolted on top, all around the edge of the floor.' },
  trim: { name: 'Lights and trim', subtitle: 'The character lives in the details', description: 'Headlights, indicators, tail lights, bumpers, aluminum moldings, handles, wipers, mirror, and the plates.', working: 'Headlights light the road; tail lights and indicators warn whoever is behind. Switch the controls on to see lights and wipers at work.' },
};

export function localGroups(locale: Locale) {
  return groups.map(group => locale === 'en' ? { ...group, ...englishGroups[group.id] } : group);
}

/** Name of a part in the interface language. */
export function localPiece(piece: Pick<Piece, 'label' | 'labelEn'>, locale: Locale) {
  return locale === 'pt-BR' ? piece.label : piece.labelEn || piece.label;
}

/** One sentence about the real part, when the catalog has it. */
export function localInfo(piece: Pick<Piece, 'info' | 'infoEn'>, locale: Locale) {
  return (locale === 'pt-BR' ? piece.info : piece.infoEn || piece.info) || '';
}

export function translate(locale: Locale, en: string, pt: string) { return locale === 'en' ? en : pt; }
