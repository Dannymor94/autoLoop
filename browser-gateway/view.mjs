// Pure presentation + conservative recovery policy, independent of Chrome.
export function view(observation,routeMatches,hasRoute,receipt){
  if(!observation?.snapshot||observation.error)return {kind:"offline",title:"Нет связи с GitHub",hint:"Копирование остановлено до успешной проверки."};
  const q=observation.snapshot,c=q.commands.find(x=>x.state!=="ACKED");
  if(!c)return {kind:"done",title:"Очередь завершена",hint:"Все подтверждения получены."};
  if(c.state==="UNKNOWN")return {kind:"unknown",title:"Требуется сверка",hint:"Диспетчер должен проверить результат. Повтор запрещён."};
  if(c.state==="CLAIMED")return {kind:"claimed",title:"Команда принята",hint:"Ожидается подтверждение от диспетчера."};
  if(!hasRoute)return {kind:"bind",title:"Подключите рабочий чат",hint:"Укажите нужный проект в настройках."};
  if(!routeMatches)return {kind:"wrong",title:"Открыт другой чат",hint:"Перейдите в привязанный рабочий чат."};
  if(receipt?.state==="COPY_RESERVED")return {kind:"recover",title:"Копирование прервано",hint:"Проверьте, что команда не отправлялась. Требуется явное подтверждение восстановления."};
  if(receipt?.state==="COPIED_NOT_SENT")return {kind:"copied",title:"Команда скопирована",hint:"Вставьте её в чат и отправьте. Это ещё не ACK."};
  if(receipt)return {kind:"unknown",title:"Неизвестная локальная запись",hint:"Требуется сверка. Повтор запрещён."};
  return {kind:"ready",title:"Новая команда",hint:"Скопируйте, затем отправьте вручную в этом чате."};
}
export function recoverReceipt(q,c,receipt,confirmed){
  if(!confirmed||!c||q.commands.find(x=>x.state==="READY")?.command_id!==c.command_id||receipt?.state!=="COPY_RESERVED")
    throw Error("Восстановление не разрешено");
  // Keep history; caller writes explicit recovery audit before clearing active reservation.
  return {previous:receipt,reason:"OWNER_ATTESTED_NOT_SENT"};
}
