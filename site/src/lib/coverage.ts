// What we hold for each followed municipality (/tietoa/ coverage matrix): which kinds of data
// exist, how many, and from when to when. Everything here is counted from the files at build time.
import { places as cities, meetingFiles, peopleFile, speeches, type City } from './data';
import { cityBriefs } from './briefs';
import { budget } from './budget';
import { serviceData } from './services';
import { initiativeFile } from './initiatives';

export type CoverageKey = 'agenda' | 'minutes' | 'votes' | 'people' | 'speeches' | 'briefs' | 'budget' | 'services' | 'initiatives';
export const COVERAGE_KEYS: CoverageKey[] = ['agenda', 'minutes', 'votes', 'people', 'speeches', 'briefs', 'budget', 'services', 'initiatives'];
export interface CoverageRow { city: City; from?: string; to?: string; n: Record<CoverageKey, number> }

export function coverageRows(): CoverageRow[] {
  return cities().filter((c) => c.enabled).map((city) => {
    const files = meetingFiles(city.id);
    const dates = files.map((f) => f.meeting.date).sort();
    const n: Record<CoverageKey, number> = {
      agenda: files.filter((f) => f.meeting.stage === 'agenda').length,
      minutes: files.filter((f) => f.meeting.stage !== 'agenda').length,
      votes: files.reduce((s, f) => s + f.items.reduce((k, i) => k + i.votes.length, 0), 0),
      people: peopleFile(city.id).persons.length,
      speeches: speeches(city.id).length,
      briefs: cityBriefs(city.id).size,
      budget: budget(city.id)?.years.length ?? 0,
      services: serviceData(city.id)?.years.length ?? 0,
      initiatives: initiativeFile(city.id)?.initiatives.length ?? 0,
    };
    return { city, from: dates[0], to: dates[dates.length - 1], n };
  });
}
