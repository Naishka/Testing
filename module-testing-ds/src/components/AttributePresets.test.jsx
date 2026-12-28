import React, {useState} from "react";
import {fireEvent, render, screen} from "@testing-library/react";
import AttributePresets from "./AttributePresets";
import {parseAttributeGroups} from "../services/datasetApi";
import {ATTRIBUTE_PRESETS, mergeAttributePreset} from "../utils/attributePresets";

function Form() {
  const [text,setText]=useState("сезон: зимой => моя метка\nместо: в лесу");
  return <><AttributePresets groupsText={text} setGroupsText={setText} /><textarea aria-label="Признаки" value={text} onChange={(e)=>setText(e.target.value)} /></>;
}

test("добавляет сезоны без повторов и сохраняет пользовательскую метку", () => {
  render(<Form />);
  fireEvent.click(screen.getByRole("button",{name:"Сезон (4)"}));
  fireEvent.click(screen.getByRole("button",{name:"Сезон (4)"}));
  const groups=parseAttributeGroups(screen.getByLabelText("Признаки").value);
  expect(groups[0].values).toHaveLength(4);
  expect(groups[0].values[0]).toEqual({text:"зимой",value:"моя метка"});
  expect(groups[0].values).toContainEqual({text:"осенью",value:"осень"});
});

test("добавляет больше четырёх групп, сохраняя введённые значения", () => {
  render(<Form />);
  fireEvent.click(screen.getByRole("button",{name:"Регион (3)"}));
  fireEvent.click(screen.getByRole("button",{name:"Стадия развития (3)"}));
  const previous=screen.getByLabelText("Признаки").value;
  fireEvent.click(screen.getByRole("button",{name:"Погода (3)"}));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(parseAttributeGroups(screen.getByLabelText("Признаки").value)).toHaveLength(5);
  expect(screen.getByLabelText("Признаки").value).toContain(previous);
  expect(parseAttributeGroups(previous)[2].values[0]).toEqual({text:"в Иркутской области",value:"Иркутская область"});
});

test("готовые значения соблюдают пределы API", () => {
  expect(ATTRIBUTE_PRESETS).toHaveLength(8);
  for (const preset of ATTRIBUTE_PRESETS) {
    expect(preset.values.length).toBeLessThanOrEqual(10);
    expect(mergeAttributePreset([],preset)[0].values).toEqual(preset.values);
  }
});
