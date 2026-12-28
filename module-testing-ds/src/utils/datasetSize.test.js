import { estimateDatasetSize } from "./datasetSize";

const objects = Array.from({length: 1507}, (_, i) => ({name:`Объект ${i}`, aliases:[]}));
const templates = Array.from({length:6}, (_, i) => ({modality:["text","image","map"][i % 3],text:"{object}",alternate:"{object}."}));
const value = {objects,templates,modalities:["text","image","map"],word_order:true,
  typos_enabled:true,typos_per_phrase:1,include_attributes:true,
  attribute_groups:[{values:["зимой","летом"]},{values:["в лесу","у воды"]}]};

test("считает все комбинации полного Excel и не считает число ошибок дополнительным множителем", () => {
  expect(estimateDatasetSize({...value,typo_count:2})).toEqual({objects:1507,forms:1507,patterns:12,attributes:9,typoVariants:2,upperBound:325512});
  expect(estimateDatasetSize({...value,include_attributes:false}).upperBound).toBe(36168);
});

test("учитывает словарь действий вместо неиспользуемых шаблонов", () => {
  const actions=[{modality:"text",forms:["Расскажи","Сообщи"]},{modality:"map",forms:["Покажи"]}];
  expect(estimateDatasetSize({...value,use_actions:true,actions,modalities:["text"],include_attributes:false}).upperBound).toBe(12056);
});

test("в режиме названий учитывает выбранные падежи и синонимы", () => {
  const data={...value,objects:[{name:"Осина",aliases:["Тополь дрожащий"]}],mode:"objects",object_cases:["nomn","ablt"],include_attributes:false,use_aliases:true};
  expect(estimateDatasetSize(data).upperBound).toBe(8);
  expect(estimateDatasetSize({...data,use_aliases:false,typos_enabled:false}).upperBound).toBe(2);
});
