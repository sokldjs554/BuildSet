export function thicken(ctx,width,height,threshold,grow){
 const pixels=ctx.getImageData(0,0,width,height)
 const mask=new Uint8Array(width*height)
 for(let i=0;i<mask.length;i++)mask[i]=pixels.data[4*i+1]<threshold
 for(let i=0;i<mask.length;i++){
  const dark=mask[i]||grow&&(mask[i-width]||mask[i+width]||(i%width&&mask[i-1])||((i+1)%width&&mask[i+1]))
  pixels.data.fill(dark?0:255,i*4,i*4+3)
 }
 ctx.putImageData(pixels,0,0)
}
// END
