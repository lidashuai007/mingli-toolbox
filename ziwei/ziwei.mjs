import iztro from "iztro";

const { astro } = iztro;

const [year, month, day, hour, gender, targetDate] = process.argv.slice(2);
const y = parseInt(year, 10);
const m = parseInt(month, 10);
const d = parseInt(day, 10);
const h = parseInt(hour, 10);

function timeIndexFromHour(hour) {
  if (hour === 0) return 0;
  if (hour === 23) return 12;
  return Math.ceil(hour / 2);
}

const timeIndex = timeIndexFromHour(h);
const a = astro.astrolabeBySolarDate(`${y}-${m}-${d}`, timeIndex, gender, true, "zh-CN");

const yearly = targetDate
  ? (() => {
      const horoscope = a.horoscope(targetDate, timeIndex);
      return {
        name: horoscope.yearly.name,
        heavenlyStem: horoscope.yearly.heavenlyStem,
        earthlyBranch: horoscope.yearly.earthlyBranch,
        index: horoscope.yearly.index,
        palaceNames: horoscope.yearly.palaceNames || [],
        mutagen: horoscope.yearly.mutagen || [],
        stars: (horoscope.yearly.stars || []).map((arr) => (arr || []).map((s) => s.name)),
      };
    })()
  : null;

const result = {
  chineseDate: a.chineseDate,
  soul: a.soul,
  body: a.body,
  fiveElementsClass: a.fiveElementsClass,
  zodiac: a.zodiac,
  sign: a.sign,
  decadalList: a.decadalList().map((d) => ({
    index: d.index,
    palaceName: d.palaceName,
    ageRange: d.ageRange,
    yearRange: d.yearRange,
    heavenlyStem: d.heavenlyStem,
    earthlyBranch: d.earthlyBranch,
    mutagen: d.mutagen || [],
  })),
  yearly,
  palaces: a.palaces.map((p) => ({
    name: p.name,
    heavenlyStem: p.heavenlyStem,
    earthlyBranch: p.earthlyBranch,
    isBodyPalace: p.isBodyPalace,
    isOriginalPalace: p.isOriginalPalace,
    majorStars: p.majorStars.map((s) => ({ name: s.name, mutagen: s.mutagen || "" })),
    minorStars: p.minorStars.map((s) => s.name),
    adjectiveStars: (p.adjectiveStars || []).map((s) => s.name),
    decadal: p.decadal ? { range: p.decadal.range, heavenlyStem: p.decadal.heavenlyStem, earthlyBranch: p.decadal.earthlyBranch } : null,
  })),
};

console.log(JSON.stringify(result));
