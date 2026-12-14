/** 한 번 만들어진 A2UI processor가 최신 action 처리기를 호출하도록 잇는다. */
export class ActionRelay<T> {
  private handler: (value: T) => void = () => undefined

  setHandler(handler: (value: T) => void): void {
    this.handler = handler
  }

  dispatch(value: T): void {
    this.handler(value)
  }
}
